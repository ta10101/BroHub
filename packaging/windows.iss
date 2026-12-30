; Per-user installer: no administrator rights needed.
#ifndef AppVersion
  #error Pass /DAppVersion=x.y.z
#endif

[Setup]
AppId={{6D0B1D52-0C5B-4E0F-9B0E-2F6C1B7F4A31}
AppName=BroHub
AppVersion={#AppVersion}
AppPublisher=ta10101
AppPublisherURL=https://github.com/ta10101/BroHub
DefaultDirName={localappdata}\Programs\BroHub
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\BroHub.exe
OutputDir=..\dist
OutputBaseFilename=BroHub-windows-setup
WizardStyle=modern

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist\BroHub.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\BroHub"; Filename: "{app}\BroHub.exe"
Name: "{userdesktop}\BroHub"; Filename: "{app}\BroHub.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\BroHub.exe"; Description: "Open BroHub"; Flags: nowait postinstall skipifsilent
