"""Register the HooWaaH right-click menu in Windows Explorer.

    python install_menu.py            install / refresh
    python install_menu.py --remove   uninstall

Writes to HKEY_CURRENT_USER only, so no administrator rights are needed.
"""

import os
import subprocess
import sys
import winreg

from app import BASE, FFMPEG, FROZEN, IN_EXT, LAUNCHER, NO_WINDOW, OUT_EXT

ICON = os.path.join(BASE, "ui", "img", "hoowaah.ico")
# Installed build: the exe is the whole command. Source checkout: pythonw runs
# the script, so that the console window does not flash on every conversion.
if FROZEN:
    COMMAND = f'"{LAUNCHER}"'
else:
    PYW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    COMMAND = f'"{PYW}" "{LAUNCHER}"'
ROOT = r"Software\Classes\SystemFileAssociations"
KEY = "HooWaaH"

# What each file kind offers. Video also offers audio-only targets.
MENU = {
    "image": OUT_EXT["image"],
    "audio": OUT_EXT["audio"],
    "video": OUT_EXT["video"] + ["mp3", "wav"],
}


def make_icon():
    if os.path.isfile(ICON):
        return
    src = os.path.join(BASE, "ui", "img", "icon.png")
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", src,
                    "-vf", "scale=256:256", ICON],
                   creationflags=NO_WINDOW, check=True)


def set_values(path, values):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)


def delete_tree(path):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            while True:
                try:
                    delete_tree(path + "\\" + winreg.EnumKey(key, 0))
                except OSError:
                    break
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
    except FileNotFoundError:
        pass


def install():
    if not FROZEN and not os.path.isfile(PYW):
        sys.exit(f"pythonw.exe tidak ditemukan di {PYW}")
    make_icon()

    for kind, exts in IN_EXT.items():
        for ext in exts:
            root = f"{ROOT}\\.{ext}\\shell\\{KEY}"
            # SubCommands as an empty string is what turns this into a flyout.
            set_values(root, {
                "MUIVerb": "Convert dengan HooWaaH",
                "Icon": ICON,
                "SubCommands": "",
                "MultiSelectModel": "Document",
            })
            set_values(f"{root}\\shell\\00open", {"MUIVerb": "Buka di HooWaaH"})
            set_values(f"{root}\\shell\\00open\\command",
                       {None: f'{COMMAND} "%1"'})

            for i, target in enumerate(t for t in MENU[kind] if t != ext):
                sub = f"{root}\\shell\\{i + 1:02d}{target}"
                label = f"ke {target.upper()}"
                if kind == "video" and target in OUT_EXT["audio"]:
                    label = f"ke {target.upper()} (audio saja)"
                set_values(sub, {"MUIVerb": label})
                set_values(f"{sub}\\command",
                           {None: f'{COMMAND} --convert {target} "%1"'})

    total = sum(len(v) for v in IN_EXT.values())
    print(f"Terpasang untuk {total} ekstensi file.")
    print("Klik kanan file gambar/audio/video -> 'Convert dengan HooWaaH'.")


def remove():
    for exts in IN_EXT.values():
        for ext in exts:
            delete_tree(f"{ROOT}\\.{ext}\\shell\\{KEY}")
    print("Menu klik kanan HooWaaH dihapus.")


if __name__ == "__main__":
    if sys.platform != "win32":
        sys.exit("Hanya untuk Windows.")
    remove() if "--remove" in sys.argv else install()
