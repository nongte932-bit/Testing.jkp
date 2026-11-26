; Inno Setup script - makes JokpoonTimer_Setup.exe (a real installer)
; 1) Run build_exe.bat first (creates dist\JokpoonTimer.exe)
; 2) Install Inno Setup (jrsoftware.org), open this file, press Compile (Ctrl+F9)
; 3) The installer appears in the "installer" folder

[Setup]
AppName=Jokpoon Timer
AppVersion=2.0
DefaultDirName={autopf}\JokpoonTimer
DefaultGroupName=Jokpoon Timer
PrivilegesRequired=lowest
OutputDir=installer
OutputBaseFilename=JokpoonTimer_Setup
Compression=lzma
SolidCompression=yes
UninstallDisplayIcon={app}\JokpoonTimer.exe

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "dist\JokpoonTimer.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Jokpoon Timer"; Filename: "{app}\JokpoonTimer.exe"
Name: "{autodesktop}\Jokpoon Timer"; Filename: "{app}\JokpoonTimer.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\JokpoonTimer.exe"; Description: "Launch Jokpoon Timer"; Flags: nowait postinstall skipifsilent
