# HooWaaH

Offline converter for images, audio, and video on Windows. Right-click a file
in Explorer, pick a format, done. ffmpeg does the conversion; the UI is a thin
window on top.

![HooWaaH converting three files](docs/screenshot.png)

## Download

**[Download HooWaaH Setup (69 MB)](../../releases/latest)**

Windows 10/11, 64-bit. Installs per user, so there is no UAC prompt, into
`%LOCALAPPDATA%\Programs\HooWaaH`. ffmpeg is bundled - nothing else to install,
and nothing is ever uploaded anywhere. The wizard offers the Explorer
right-click menu and a desktop icon. Uninstall from Settings > Apps removes the
files, the menu and the shortcuts.

The installer is not code-signed, so Windows shows **"Windows protected your
PC"** the first time. Click *More info* > *Run anyway*. Building reputation with
SmartScreen needs a code-signing certificate (about $200/year).

## What it does

- Right-click any image, audio or video file and convert it in one click
- 39 input formats, 21 output formats, including video to audio-only (mp4 to mp3)
- Convert many files at once; more right-clicks queue into the same window
- Fully offline - no account, no upload, no telemetry
- Never overwrites: an existing file becomes `name (1).ext`

## Building the installer

```
python build.py          exe + installer
python build.py --exe    exe only, skips the slow compression pass
```

Needs PyInstaller and Inno Setup (`winget install JRSoftware.InnoSetup`), plus
`bin/` filled with a GPL **shared** ffmpeg build:

1. Download `ffmpeg-master-latest-win64-gpl-shared.zip` from
   https://github.com/BtbN/FFmpeg-Builds/releases
2. Copy everything in its `bin/` except `ffplay.exe`, plus `LICENSE.txt`, into `bin/`

Shared, not static: the static build is 264 MB because ffmpeg.exe and
ffprobe.exe each carry their own copy of every codec. GPL, not LGPL: the LGPL
build ships without libx264 and libmp3lame, so most conversions fail with
"Encoder not found". Bundling GPL ffmpeg binaries means the GPL applies to
them - keep `bin/LICENSE.txt` in the installer (it is the license page of the
wizard) and point users at the source above.

## Running from source



- Windows 10/11
- Python 3.10+
- `pip install pywebview`
- ffmpeg on PATH, or `ffmpeg.exe` + `ffprobe.exe` dropped into `bin/`

```
python app.py                         # open the window
python app.py --convert mp3 clip.mp4  # convert straight away
python app.py --install-menu          # register the right-click menu
python app.py --remove-menu           # unregister it
```

## Right-click menu

The installer registers it. From a source checkout use `--install-menu` above;
either way the keys go under HKEY_CURRENT_USER, so no admin rights are needed.

Right-click any image, audio, or video file → **Convert dengan HooWaaH** → pick a
format. On Windows 11 the entry lives under **Show more options** (Shift+F10),
because the new context menu only accepts packaged MSIX handlers.

Selecting several files and converting them at once works: each one is handed to
the single open window, which converts them in order.

## Formats

| From | To |
|---|---|
| png jpg jpeg webp bmp tif tiff gif avif heic heif ico jfif ppm tga | png jpg webp bmp tiff gif avif ico |
| mp3 wav flac aac ogg oga m4a opus wma aiff aif amr | mp3 wav flac aac ogg m4a opus |
| mp4 mkv avi mov webm flv wmv m4v mpeg mpg ts 3gp ogv | mp4 mkv avi mov webm gif, plus any audio format (audio-only) |

Output lands next to the source file unless another folder is picked. An existing
file is never overwritten — `name (1).ext` is used instead.

## Artwork

`ui/img/` is generated from `Assets/` by `python extract_icons.py` - the file
category and feature icons are cut out of the brand sheet, the mascot and
wordmark are resized. Re-run it if the artwork changes.

## Tests

```
python test_convert.py
```

Builds real test media with ffmpeg and converts it across every category.

## Notes on the UI layer

Two bugs here caused most of the trouble, both worth remembering:

- **Everything on `Api` that is not a page-callable method starts with `_`.**
  Before pywebview signals the page ready it walks the js_api object with
  `dir()` and recurses into every public attribute that is an object. A plain
  `self.window` therefore walks the whole pywebview object graph; it never
  finishes, so `loaded` is never set and the window hangs. `test_convert.py`
  pins the exposed surface to nine methods.
- **ffmpeg's stderr goes to a temp file, never an unread pipe.** Reading only
  stdout for progress leaves stderr to fill its 64 KB buffer, at which point
  ffmpeg blocks, stdout stops, and both sides wait forever. Short clips never
  hit it; a three-minute video does.

Three WebView2 quirks on Windows shaped the code, all of them worked around in
`app.py` with a comment at the site:

- `webview.start()` must run with `private_mode=False` and a fixed `storage_path`.
  With the default private profile, WebView2 fails to finish initialising roughly
  half the time when launched detached (which is how Explorer launches it).
- Loading the UI from a file or an http URL leaves the page without pywebview's JS
  bridge. The page is inlined into one HTML string instead (`page_html()`), and
  that string has to stay small - around 470 KB it starts failing to load again,
  which is why `extract_icons.py` exports every image at about twice its
  on-screen size and no larger.
- Python cannot reliably push into the page with `evaluate_js`, so the page polls
  `Api.drain()` for events. The poll chains with `setTimeout` and waits for each
  reply: pywebview runs every api call on a fresh thread and marshals the result
  back through the UI thread, so a `setInterval` that does not wait piles calls
  up until the window stops responding.
- The bridge still fails to come up now and then, so `--convert` starts the
  conversion from Python the moment the window is created. The page is only a
  viewer; it catches up on the queued events whenever it loads.

The window icon comes from `webview.start(icon=...)`, which the pywebview docs
list as GTK/QT-only but WinForms honours too. It must be an `.ico` with no
256 px entry (Pillow stores that one PNG-compressed and System.Drawing rejects
the file), and `SetCurrentProcessExplicitAppUserModelID` has to run before the
window exists or the taskbar groups it under pythonw.exe and shows that icon.

Single-instance coordination uses a lock file plus an inbox folder under
`%TEMP%\hoowaah`, not a socket: a listening socket triggers the Windows firewall
prompt, which also blocks WebView2 startup.
