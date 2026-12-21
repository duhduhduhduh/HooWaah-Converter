; Inno Setup script for HooWaaH. Build it through build.py, which compiles the
; app first and passes AppVersion in.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{8F3C21A4-6B4E-4C7D-9E2A-4A1B7C905D3E}
AppName=HooWaaH
AppVersion={#AppVersion}
AppPublisher=HooWaaH
DefaultDirName={autopf}\HooWaaH
DefaultGroupName=HooWaaH
UninstallDisplayIcon={app}\HooWaaH.exe
OutputDir=dist
OutputBaseFilename=HooWaaH-Setup-{#AppVersion}
SetupIconFile=ui\img\hoowaah.ico
WizardStyle=modern
; The payload is ~227 MB of ffmpeg, so compression is worth the build time.
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Per-user install: no UAC prompt, and more importantly the right-click menu
; lives in HKEY_CURRENT_USER, which an elevated uninstaller could not clean up
; because it would be looking at the administrator's hive instead.
PrivilegesRequired=lowest
LicenseFile=bin\LICENSE.txt
DisableProgramGroupPage=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "menu"; Description: "Tambahkan menu klik kanan di Explorer"; GroupDescription: "Integrasi:"
Name: "desktopicon"; Description: "Buat ikon di Desktop"; GroupDescription: "Shortcut:"

[Files]
Source: "dist\HooWaaH\HooWaaH.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\HooWaaH\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\HooWaaH"; Filename: "{app}\HooWaaH.exe"
Name: "{group}\Uninstall HooWaaH"; Filename: "{uninstallexe}"
Name: "{autodesktop}\HooWaaH"; Filename: "{app}\HooWaaH.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\HooWaaH.exe"; Parameters: "--install-menu"; Flags: runhidden; Tasks: menu
Filename: "{app}\HooWaaH.exe"; Description: "Jalankan HooWaaH"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\HooWaaH.exe"; Parameters: "--remove-menu"; Flags: runhidden; RunOnceId: "removemenu"

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\Temp\hoowaah"
