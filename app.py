"""HooWaaH - offline image/audio/video converter. UI in ./ui, conversion by ffmpeg."""

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import webview

FROZEN = getattr(sys, "frozen", False)
# Read-only payload (ui/, bin/): inside the bundle when frozen, next to the
# source otherwise. sys._MEIPASS is where PyInstaller unpacks it.
BASE = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
# What the right-click menu has to launch.
LAUNCHER = sys.executable if FROZEN else os.path.abspath(__file__)
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
# A second launch (e.g. another right-click while the window is open) drops its
# files in INBOX for the running instance instead of opening a second window.
STATE = os.path.join(tempfile.gettempdir(), "hoowaah")
INBOX = os.path.join(STATE, "inbox")
LOCK = os.path.join(STATE, "instance.lock")

if sys.platform == "win32":
    import ctypes
    import msvcrt

    def _lock(fh):
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)

    def _own_taskbar_button():
        """Without an app id, Windows groups the window under pythonw.exe and
        shows that executable's icon in the taskbar instead of ours."""
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("HooWaaH.Converter")
else:
    import fcntl

    def _lock(fh):
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _own_taskbar_button():
        pass


def _tool(name):
    """Prefer a copy bundled in ./bin so the app works without a system ffmpeg."""
    local = os.path.join(BASE, "bin", name + (".exe" if sys.platform == "win32" else ""))
    return local if os.path.isfile(local) else (shutil.which(name) or name)


FFMPEG = _tool("ffmpeg")
FFPROBE = _tool("ffprobe")

IN_EXT = {
    "image": "png jpg jpeg webp bmp tif tiff gif avif heic heif ico jfif ppm tga".split(),
    "audio": "mp3 wav flac aac ogg oga m4a opus wma aiff aif amr".split(),
    "video": "mp4 mkv avi mov webm flv wmv m4v mpeg mpg ts 3gp ogv".split(),
}
OUT_EXT = {
    "image": "png jpg webp bmp tiff gif avif ico".split(),
    "audio": "mp3 wav flac aac ogg m4a opus".split(),
    "video": "mp4 mkv avi mov webm gif".split(),
}
KIND_OF = {e: k for k, exts in IN_EXT.items() for e in exts}

# Video inputs can also be converted down to audio-only.
TARGETS = {"image": ["image"], "audio": ["audio"], "video": ["video", "audio"]}

AUDIO_ARGS = {
    "mp3": ["-c:a", "libmp3lame", "-b:a", "192k"],
    "wav": ["-c:a", "pcm_s16le"],
    "flac": ["-c:a", "flac"],
    "aac": ["-c:a", "aac", "-b:a", "192k"],
    "m4a": ["-c:a", "aac", "-b:a", "192k"],
    "ogg": ["-c:a", "libvorbis", "-q:a", "5"],
    "opus": ["-c:a", "libopus", "-b:a", "128k"],
}
VIDEO_ARGS = {
    "mp4": ["-c:v", "libx264", "-crf", "23", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"],
    "mkv": ["-c:v", "libx264", "-crf", "23", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"],
    "mov": ["-c:v", "libx264", "-crf", "23", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"],
    "avi": ["-c:v", "mpeg4", "-qscale:v", "4", "-c:a", "libmp3lame", "-b:a", "192k"],
    "webm": ["-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0", "-c:a", "libopus"],
    # ponytail: single-pass gif, no palette. Add palettegen/paletteuse if banding shows.
    "gif": ["-vf", "fps=12,scale=480:-1:flags=lanczos", "-loop", "0"],
}
IMAGE_ARGS = {
    "jpg": ["-pix_fmt", "yuvj420p", "-q:v", "2"],
    "webp": ["-quality", "90"],
    "avif": ["-c:v", "libaom-av1", "-crf", "30", "-still-picture", "1"],
    "ico": ["-vf", "scale=256:256"],
}


def ext_of(path):
    return os.path.splitext(path)[1].lstrip(".").lower()


def duration_of(path):
    try:
        out = subprocess.run(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", path],
            capture_output=True, text=True, creationflags=NO_WINDOW, timeout=30,
        ).stdout.strip()
        return float(out)
    except (ValueError, OSError, subprocess.SubprocessError):
        return 0.0


def build_cmd(src, dst, out_ext, src_kind):
    out_kind = next(k for k, v in OUT_EXT.items() if out_ext in v) if src_kind != "video" \
        else ("audio" if out_ext in OUT_EXT["audio"] else "video")
    args = ["-y", "-i", src]
    if out_kind == "audio":
        args += ["-vn"] + AUDIO_ARGS.get(out_ext, [])
    elif src_kind == "image":
        args += ["-frames:v", "1"] + IMAGE_ARGS.get(out_ext, [])
    else:
        args += VIDEO_ARGS.get(out_ext, [])
        if out_ext == "gif":
            args += ["-an"]
    return [FFMPEG, "-hide_banner", "-nostats", "-progress", "pipe:1"] + args + [dst]


def unique_path(path):
    """Never silently overwrite an existing file; append (1), (2), ..."""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(f"{stem} ({n}){ext}"):
        n += 1
    return f"{stem} ({n}){ext}"


class Api:
    """Everything the page can call. Every other attribute starts with "_".

    Before pywebview declares the page ready it walks this object with dir()
    to publish its methods, and recurses into any public attribute that is an
    object. A plain `self._window` therefore sends it into the whole pywebview
    object graph, where it spins long enough that the bridge is never finished
    and the window hangs. Names starting with "_" are skipped.
    """

    def __init__(self):
        self._window = None
        self._outbox = []
        self._jobs = []
        self._jobs_lock = threading.Lock()
        self._last_id = 0
        self._cancelled = False
        self._proc = None
        self._busy = False

    # --- helpers ------------------------------------------------------
    def _emit(self, event, data):
        """Park an event for the page to pick up on its next drain().

        Pushing with evaluate_js would be the obvious way, but it waits on
        pywebview's internal 'page loaded' flag, and WebView2 sets that flag
        only sometimes - when it does not, every push hangs forever. Letting
        the page pull instead never touches that flag.
        """
        if event == "progress":
            # Only the latest percentage matters; without this the outbox grows
            # without bound whenever the page is slow to drain it.
            self._outbox = [e for e in self._outbox
                            if not (e[0] == "progress" and e[1]["id"] == data["id"])]
        self._outbox.append([event, data])

    def _describe(self, path):
        ext = ext_of(path)
        kind = KIND_OF.get(ext)
        if not kind or not os.path.isfile(path):
            return None
        targets = []
        for t in TARGETS[kind]:
            targets += OUT_EXT[t]
        self._last_id += 1
        return {
            "id": self._last_id,
            "path": path,
            "name": os.path.basename(path),
            "ext": ext,
            "kind": kind,
            "size": os.path.getsize(path),
            "targets": [t for t in targets if t != ext],
        }

    # --- exposed to JS ------------------------------------------------
    def drain(self):
        """Hand the page every event queued since its last call."""
        out, self._outbox = self._outbox, []
        return out

    def ready(self):
        """Called by the page once pywebview is wired up.

        The window `loaded` event races with WebView2 startup and is missed
        often enough to be unusable, so the page tells us instead.
        """
        threading.Thread(target=self._after_ready, daemon=True).start()

    def _after_ready(self):
        # Only drag & drop needs the page-loaded flag: it reads real paths off
        # the drop event, which the page itself cannot see. If the flag never
        # arrives, drag & drop stays inert and "Pilih file" still works.
        zone = self._window.dom.get_element("#dropzone")
        if zone:
            zone.events.drop += self._on_drop

    def _on_drop(self, event):
        files = event.get("dataTransfer", {}).get("files", [])
        paths = [f["pywebviewFullPath"] for f in files if f.get("pywebviewFullPath")]
        added = self.add_paths(paths)
        if added:
            self._emit("dropped", added)

    def queue(self, paths, out_ext=None, autostart=False):
        """Put files in the queue, and with autostart begin converting them.

        Conversion is started here rather than from the page, so a right-click
        still converts even on the runs where WebView2 never brings the JS
        bridge up. The page finds out by draining the events afterwards.
        """
        added = self.add_paths(paths)
        if not added:
            return []
        jobs = [{"id": f["id"], "path": f["path"], "out_ext": out_ext}
                for f in added if out_ext in f["targets"]] if autostart else []
        self._emit("queued", {"files": added, "out_ext": out_ext,
                              "started": [j["id"] for j in jobs]})
        if jobs:
            self.start(jobs, None)
        return added

    def add_paths(self, paths):
        return [f for f in (self._describe(p) for p in paths) if f]

    def pick_files(self):
        every = sorted({e for v in IN_EXT.values() for e in v})
        result = self._window.create_file_dialog(
            webview.OPEN_DIALOG,
            allow_multiple=True,
            file_types=(
                "Semua file didukung (" + ";".join("*." + e for e in every) + ")",
                "Gambar (" + ";".join("*." + e for e in IN_EXT["image"]) + ")",
                "Audio (" + ";".join("*." + e for e in IN_EXT["audio"]) + ")",
                "Video (" + ";".join("*." + e for e in IN_EXT["video"]) + ")",
                "Semua file (*.*)",
            ),
        )
        return self.add_paths(list(result or []))

    def pick_output_dir(self):
        result = self._window.create_file_dialog(webview.FOLDER_DIALOG)
        return result[0] if result else None

    def open_folder(self, path):
        folder = path if os.path.isdir(path) else os.path.dirname(path)
        if sys.platform == "win32":
            os.startfile(folder)
        else:
            subprocess.Popen(["xdg-open" if sys.platform != "darwin" else "open", folder])

    def cancel(self):
        with self._jobs_lock:
            self._cancelled = True
            self._jobs.clear()
        if self._proc and self._proc.poll() is None:
            self._proc.kill()

    def start(self, jobs, out_dir):
        """Append to the work queue; the worker picks it up as it goes."""
        with self._jobs_lock:
            self._jobs += [(job, out_dir) for job in jobs]
            if self._busy:
                return True
            self._busy = True
            self._cancelled = False
        threading.Thread(target=self._run_all, daemon=True).start()
        return True

    # --- worker -------------------------------------------------------
    def _run_all(self):
        done = total = 0
        while True:
            with self._jobs_lock:
                if self._cancelled or not self._jobs:
                    self._busy = False
                    break
                job, out_dir = self._jobs.pop(0)
            total += 1
            try:
                dst = self._run_one(job, out_dir)
                done += 1
                self._emit("done", {"id": job["id"], "output": dst})
            except Exception as exc:  # surface the failure, keep the queue going
                self._emit("failed", {"id": job["id"], "error": str(exc)})
        self._emit("finished", {"done": done, "total": total,
                                "cancelled": self._cancelled})

    def _run_one(self, job, out_dir):
        src = job["path"]
        out_ext = job["out_ext"]
        folder = out_dir or os.path.dirname(src)
        os.makedirs(folder, exist_ok=True)
        stem = os.path.splitext(os.path.basename(src))[0]
        dst = unique_path(os.path.join(folder, f"{stem}.{out_ext}"))

        total = duration_of(src) if KIND_OF[ext_of(src)] != "image" else 0.0
        self._emit("progress", {"id": job["id"], "percent": 0})

        # stderr goes to a file, not a pipe: ffmpeg fills a 64 KB pipe buffer on
        # any file that produces a few warnings, then blocks waiting for someone
        # to read it, so the progress stream on stdout stops and both sides wait
        # on each other forever.
        errfile = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
        self._proc = subprocess.Popen(
            build_cmd(src, dst, out_ext, KIND_OF[ext_of(src)]),
            stdout=subprocess.PIPE, stderr=errfile,
            text=True, creationflags=NO_WINDOW,
        )
        for line in self._proc.stdout:
            if total and line.startswith("out_time_us="):
                try:
                    pct = min(99, int(float(line.split("=")[1]) / 1e6 / total * 100))
                except ValueError:
                    continue
                self._emit("progress", {"id": job["id"], "percent": pct})
        self._proc.wait()
        errfile.seek(0)
        err = errfile.read()
        errfile.close()
        if self._proc.returncode != 0:
            if self._cancelled:
                raise RuntimeError("Dibatalkan")
            tail = [l for l in err.strip().splitlines() if l.strip()]
            raise RuntimeError(tail[-1] if tail else "ffmpeg gagal")
        self._emit("progress", {"id": job["id"], "percent": 100})
        return dst


def page_html():
    """Build the UI as one self-contained document.

    WebView2 here only reliably finishes navigation for inline HTML; pointing
    the window at a file or an http URL leaves the page without pywebview's JS
    bridge about two times out of three. So everything gets inlined.
    """
    ui = os.path.join(BASE, "ui")
    read = lambda *p: open(os.path.join(ui, *p), encoding="utf-8").read()
    html = read("index.html")
    html = html.replace('<link rel="stylesheet" href="style.css">',
                        "<style>" + read("style.css") + "</style>")
    html = html.replace('<script src="app.js"></script>',
                        "<script>" + read("app.js") + "</script>")
    for name in os.listdir(os.path.join(ui, "img")):
        if f"img/{name}" not in html:
            continue
        with open(os.path.join(ui, "img", name), "rb") as fh:
            data = base64.b64encode(fh.read()).decode()
        html = html.replace(f"img/{name}", f"data:image/png;base64,{data}")
    return html


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="HooWaaH", add_help=True)
    ap.add_argument("--convert", metavar="EXT",
                    help="target format; converts the given files right away")
    ap.add_argument("--install-menu", action="store_true",
                    help="add the Explorer right-click menu for this user")
    ap.add_argument("--remove-menu", action="store_true",
                    help="remove the Explorer right-click menu")
    ap.add_argument("files", nargs="*")
    return ap.parse_args(argv)


def claim_instance():
    """Take the single-instance lock, or return None if another app holds it.

    A listening socket would be the usual way, but on Windows that trips the
    firewall prompt and WebView2 then never finishes starting up. A locked
    file plus a drop folder needs no network at all. The lock is released by
    the OS when the process ends, so a crash cannot leave it stuck.
    """
    os.makedirs(INBOX, exist_ok=True)
    try:
        fh = open(LOCK, "a+")
        _lock(fh)
    except OSError:
        return None
    return fh  # held open for the life of the process


def hand_off(out_ext, files):
    """Leave the files for the running window to pick up."""
    os.makedirs(INBOX, exist_ok=True)
    job = os.path.join(INBOX, f"{os.getpid()}-{time.time_ns()}.json")
    with open(job, "w", encoding="utf-8") as fh:
        json.dump({"out_ext": out_ext, "files": files}, fh)


def watch_inbox(api):
    """Pick up files handed over by later launches."""
    def loop():
        while True:
            time.sleep(0.4)
            for name in sorted(os.listdir(INBOX)):
                job = os.path.join(INBOX, name)
                try:
                    with open(job, encoding="utf-8") as fh:
                        msg = json.load(fh)
                    os.remove(job)
                except (OSError, ValueError):
                    continue
                api.queue(msg.get("files", []), msg.get("out_ext"),
                          autostart=bool(msg.get("out_ext")))

    threading.Thread(target=loop, daemon=True).start()


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    paths = [os.path.abspath(f) for f in args.files]

    if args.install_menu or args.remove_menu:
        # In the frozen build this file runs as __main__, so install_menu's
        # "from app import ..." would otherwise load a second copy of it - or
        # fail outright, since no module named app exists there.
        sys.modules.setdefault("app", sys.modules["__main__"])
        import install_menu  # imported here: install_menu imports this module
        install_menu.remove() if args.remove_menu else install_menu.install()
        return 0

    held = claim_instance()
    if held is None:
        # Another window is already open; let it do the work.
        if paths:
            hand_off(args.convert, paths)
        return 0

    if not shutil.which(FFMPEG) and not os.path.isfile(FFMPEG):
        print("ffmpeg tidak ditemukan. Taruh ffmpeg.exe di ./bin atau install ke PATH.")
        return 1

    _own_taskbar_button()
    api = Api()
    window = webview.create_window(
        "HooWaaH - Converter Gambar, Audio & Video",
        html=page_html(),
        js_api=api,
        width=1100, height=720, min_size=(880, 600),
        background_color="#F4F6FF",
    )
    api._window = window
    watch_inbox(api)
    if paths:
        threading.Thread(target=api.queue, args=(paths, args.convert),
                         kwargs={"autostart": bool(args.convert)}, daemon=True).start()
    webview.start(private_mode=False, storage_path=os.path.join(STATE, "webview"),
                  icon=os.path.join(BASE, "ui", "img", "hoowaah.ico"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
