; Inno Setup recipe for the Windows installer. packaging\build_windows.ps1 runs it with the version and folders:
;   iscc /DAppVersion=0.9.0 /DSourceDir=dist-build\dist\Audiobook Maker /DOutputDir=dist-build windows_installer.iss
; It installs for the current user only (in AppData\Local\Programs), so it never asks for an administrator password.

#ifndef AppVersion
  #error Run through packaging\build_windows.ps1, which sets AppVersion, SourceDir and OutputDir
#endif

[Setup]
; The same AppId in every version, so a new version installs over the old one.
AppId={{3471F9F1-BC08-475A-9601-BBBF6192041E}
AppName=Audiobook Maker
AppVersion={#AppVersion}
AppVerName=Audiobook Maker {#AppVersion}
AppPublisher=Audiobook Maker
AppPublisherURL=https://github.com/sushi-samurai-glitch/audiobook-maker
AppSupportURL=https://github.com/sushi-samurai-glitch/audiobook-maker/issues
AppUpdatesURL=https://github.com/sushi-samurai-glitch/audiobook-maker/releases
AppCopyright=Free software under the GNU GPL, version 3.
DefaultDirName={autopf}\Audiobook Maker
DefaultGroupName=Audiobook Maker
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=Audiobook-Maker-{#AppVersion}-windows-x64-setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\Audiobook Maker.exe
UninstallDisplayName=Audiobook Maker
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
; The app keeps nothing of the user's in its own folder: books, voices and audiobooks stay when it is uninstalled.
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Put an icon on the desktop"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Audiobook Maker"; Filename: "{app}\Audiobook Maker.exe"
Name: "{autodesktop}\Audiobook Maker"; Filename: "{app}\Audiobook Maker.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Audiobook Maker.exe"; Description: "Open Audiobook Maker"; Flags: nowait postinstall skipifsilent

[InstallDelete]
; Files of an older version that the new one no longer has would otherwise stay and could be loaded by mistake.
Type: filesandordirs; Name: "{app}\_internal"
