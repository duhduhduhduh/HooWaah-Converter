# PyInstaller spec. Build with: pyinstaller HooWaaH.spec --noconfirm
#
# onedir, not onefile: onefile unpacks the whole payload to a temp folder on
# every launch, and the bundled ffmpeg DLLs are ~190 MB. A right-click
# conversion has to start now, not after a 190 MB copy.

# ffmpeg is deliberately absent here; build.py copies bin/ in afterwards.
# Handed to PyInstaller, its DLLs get pulled in twice - once where they were
# put, once again at the root as dependencies of ffmpeg.exe - which is 176 MB
# of duplication.
a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=[],
    datas=[("ui", "ui")],
    hiddenimports=["install_menu"],  # reached only via --install-menu
    excludes=["tkinter", "unittest", "pydoc", "PIL", "test"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="HooWaaH",
    console=False,
    icon="ui/img/hoowaah.ico",
    version_info={
        "version": "1.0.0.0",
        "description": "HooWaaH - Converter Gambar, Audio & Video",
        "product": "HooWaaH",
        "company": "HooWaaH",
    },
)
COLLECT(exe, a.binaries, a.datas, name="HooWaaH")
