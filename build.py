"""Build HooWaaH: executable, then Windows installer.

    python build.py            exe + installer
    python build.py --exe      exe only (quick, skips the slow LZMA pass)

Needs PyInstaller, and Inno Setup for the installer step.
"""

import os
import shutil
import subprocess
import sys

VERSION = "1.0.0"
BASE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(BASE, "dist", "HooWaaH")
ISCC_CANDIDATES = [
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"),
    r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    r"C:\Program Files\Inno Setup 6\ISCC.exe",
]


def run(*cmd):
    print("$", " ".join(cmd))
    subprocess.run(cmd, cwd=BASE, check=True)


def build_exe():
    if not os.path.isfile(os.path.join(BASE, "bin", "ffmpeg.exe")):
        sys.exit("bin/ffmpeg.exe missing - see README, 'Building the installer'")

    # ui/img is generated from Assets/ and not kept in git, so a fresh clone
    # has to build it before PyInstaller looks for the icon.
    if not os.path.isfile(os.path.join(BASE, "ui", "img", "hoowaah.ico")):
        run(sys.executable, "extract_icons.py")

    run(sys.executable, "-m", "PyInstaller", "HooWaaH.spec", "--noconfirm",
        "--distpath", "dist", "--workpath", "build/pyi")

    # ffmpeg is copied in rather than declared in the spec: PyInstaller would
    # ship its DLLs twice, once in bin/ and again at the root as dependencies
    # of ffmpeg.exe, for an extra 176 MB.
    target = os.path.join(DIST, "_internal", "bin")
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(os.path.join(BASE, "bin"), target)
    size = sum(os.path.getsize(os.path.join(root, f))
               for root, _, files in os.walk(DIST) for f in files)
    print(f"exe ready: {DIST}  ({size // 1024 // 1024} MB)")


def build_installer():
    iscc = next((p for p in ISCC_CANDIDATES if os.path.isfile(p)), None)
    if not iscc:
        sys.exit("Inno Setup not found - winget install JRSoftware.InnoSetup")
    run(iscc, f"/DAppVersion={VERSION}", "installer.iss")
    out = os.path.join(BASE, "dist", f"HooWaaH-Setup-{VERSION}.exe")
    print(f"installer ready: {out}  ({os.path.getsize(out) // 1024 // 1024} MB)")


if __name__ == "__main__":
    build_exe()
    if "--exe" not in sys.argv:
        build_installer()
