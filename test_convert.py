"""Self-check for the conversion engine. Run: python test_convert.py"""

import os
import subprocess
import tempfile
import threading

import app
from app import FFMPEG, NO_WINDOW, Api, build_cmd, duration_of, unique_path

TMP = tempfile.mkdtemp(prefix="hoowaah_test_")


def ffmpeg(*args):
    r = subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *args],
                       capture_output=True, text=True, creationflags=NO_WINDOW)
    assert r.returncode == 0, r.stderr
    return r


def convert(src, out_ext):
    api = Api()
    return api._run_one({"id": 1, "path": src, "out_ext": out_ext}, TMP)


def check_api_surface():
    """Api must expose methods only.

    pywebview walks this object to build the JS bridge and recurses into every
    public attribute that is an object. One public attribute holding the
    pywebview window sends it through the whole library object graph, and the
    window hangs before the page is ever ready.
    """
    public = [n for n in dir(Api) if not n.startswith("_")]
    assert set(public) == {"add_paths", "cancel", "drain", "open_folder",
                           "pick_files", "pick_output_dir", "queue", "ready",
                           "start"}, public
    instance = vars(Api())
    assert all(n.startswith("_") for n in instance), list(instance)


def check_noisy_stderr(src):
    """A chatty ffmpeg must not deadlock the conversion.

    With stderr on a pipe nobody reads, ffmpeg blocks once the 64 KB buffer
    fills, stdout stops arriving, and both ends wait on each other forever.
    -loglevel debug fills that buffer within a second.
    """
    real = app.build_cmd

    def noisy(*a, **kw):
        cmd = real(*a, **kw)
        return cmd[:1] + ["-loglevel", "debug"] + cmd[1:]

    app.build_cmd = noisy
    try:
        done = []
        worker = threading.Thread(
            target=lambda: done.append(convert(src, "mp3")), daemon=True)
        worker.start()
        worker.join(90)
        assert done, "conversion deadlocked on ffmpeg stderr"
        assert os.path.getsize(done[0]) > 0
    finally:
        app.build_cmd = real


def main():
    png = os.path.join(TMP, "pic.png")
    mp4 = os.path.join(TMP, "clip.mp4")
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x240:duration=1", "-frames:v", "1", png)
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x240:rate=15:duration=2",
           "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", mp4)

    # image -> image
    for ext in ("jpg", "webp", "bmp", "gif"):
        out = convert(png, ext)
        assert out.endswith("." + ext) and os.path.getsize(out) > 0, ext

    # video -> audio (the mp4 -> mp3 / wav case)
    for ext in ("mp3", "wav", "flac"):
        out = convert(mp4, ext)
        assert duration_of(out) > 1.5, f"{ext} duration {duration_of(out)}"

    # video -> video
    for ext in ("mkv", "avi"):
        assert os.path.getsize(convert(mp4, ext)) > 0, ext

    # audio -> audio
    assert os.path.getsize(convert(convert(mp4, "wav"), "mp3")) > 0

    # audio target strips the video stream
    assert "-vn" in build_cmd(mp4, "x.mp3", "mp3", "video")
    assert "-vn" not in build_cmd(mp4, "x.mkv", "mkv", "video")

    # never overwrite: second convert of the same pair gets a suffixed name
    first = convert(png, "jpg")
    assert convert(png, "jpg") != first
    assert unique_path(os.path.join(TMP, "nope.txt")).endswith("nope.txt")

    # unsupported input is rejected, not guessed at
    txt = os.path.join(TMP, "note.txt")
    open(txt, "w").close()
    assert Api().add_paths([txt, png]) and len(Api().add_paths([txt, png])) == 1

    # a file cannot be converted to the format it already is
    assert "png" not in Api().add_paths([png])[0]["targets"]

    check_api_surface()
    check_noisy_stderr(mp4)

    print("OK - all conversion checks passed")
    print("artifacts in", TMP)


if __name__ == "__main__":
    main()
