; The Goldfang companion's Windows installer (Inno Setup 6; 2026-11-28, the owner: "a proper installer, without
; relying on users to install python"). Built by tools/build_companion.py from dist\GoldfangCompanion (PyInstaller's
; folder, Python inside it):
;   ISCC /DVersion=0.24.0 /DSrc=<dist\GoldfangCompanion> /DOut=<dist> /DIcon=<goldfang.ico> /DSmall=<bmp> /DBig=<bmp> companion.iss
; For you alone (no admin prompt): %LOCALAPPDATA%\Programs\Goldfang Companion, a Start menu entry, start with Windows
; (a choice), Settings > Apps with an uninstaller that asks before removing your data (%LOCALAPPDATA%\Goldfang).

#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6B0C2E7A-4F3D-4C51-9E2B-7A1D5F0C9A31}
AppName=Goldfang Companion
AppVersion={#Version}
AppVerName=Goldfang Companion {#Version}
AppPublisher=Goldfang
AppPublisherURL=https://goldfang.gg
AppSupportURL=https://discord.gg/FWYU4E5hZf
AppUpdatesURL=https://goldfang.gg
AppCopyright=Goldfang contributors, GPLv3
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=
DefaultDirName={autopf}\Goldfang Companion
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableWelcomePage=no
OutputDir={#Out}
OutputBaseFilename=GoldfangCompanionSetup-{#Version}
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\GoldfangCompanion.exe
UninstallDisplayName=Goldfang Companion
WizardStyle=modern
WizardSizePercent=110
WizardImageFile={#Big}
WizardSmallImageFile={#Small}
Compression=lzma2/ultra
SolidCompression=yes
; (the companion holds this while it runs: setup and the uninstaller ask you to close it first)
AppMutex=GoldfangCompanionRunning
CloseApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
VersionInfoVersion={#Version}
VersionInfoProductName=Goldfang Companion
VersionInfoDescription=Goldfang Companion setup
; code-signed (2026-12-04, Windows' Smart App Control blocks unsigned programs outright): build_companion.py passes
; /DSign and /Sgfsign=<its signing command> when signing is set up, so the uninstaller Inno writes is signed too
#ifdef Sign
SignTool=gfsign
SignedUninstaller=yes
#endif

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
WelcomeLabel1=Goldfang Companion
WelcomeLabel2=The companion keeps Goldfang's data fresh: your auction house's prices every hour, your route at your own pace, crafting plans and a weekly review.%n%nIt sits by the clock and runs on its own. Nothing else to install.%n%nVersion {#Version}.
FinishedHeadingLabel=Goldfang Companion is installed
FinishedLabel=It will open its setup the first time: pick your World of Warcraft folder, and it does the rest.

[Tasks]
Name: "startup"; Description: "Start with Windows (recommended: it keeps your data fresh)"; GroupDescription: "Options:"

[InstallDelete]
; (the program's own files from the last version out first: a file it no longer has stayed, and the companion copied
; it into the game as part of the addon. 2026-12-01, the play session: 14 files from before the guide's split still
; sat in Goldfang's folder, and their old Bindings.xml set the guide's key bindings twice. The data in
; %LOCALAPPDATA%\Goldfang is elsewhere and not touched)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Src}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Goldfang Companion"; Filename: "{app}\GoldfangCompanion.exe"; Comment: "Goldfang's companion for World of Warcraft Forever"; AppUserModelID: "Goldfang.Companion"
Name: "{userstartup}\Goldfang Companion"; Filename: "{app}\GoldfangCompanion.exe"; Parameters: "--tray"; Tasks: startup; AppUserModelID: "Goldfang.Companion"

[Run]
Filename: "{app}\GoldfangCompanion.exe"; Description: "Open Goldfang Companion now"; Flags: postinstall nowait skipifsilent
; (an update, run silently by the companion itself: start it again, in the tray, saying it's been updated)
Filename: "{app}\GoldfangCompanion.exe"; Parameters: "--tray --updated"; Flags: nowait skipifnotsilent

[UninstallDelete]
; (the companion's own "Start with Windows" makes the same shortcut)
Type: files; Name: "{userstartup}\Goldfang Companion.lnk"

[Code]
// (2026-12-05, the review: an update lets go of the AppMutex just before it starts this, then ends a moment later; in a
// silent install, wait for the program itself to be gone, its GoldfangCompanionAlive mutex, so no file is still in use)
function InitializeSetup(): Boolean;
var
  I: Integer;
begin
  I := 0;
  if WizardSilent then
    while CheckForMutexes('GoldfangCompanionAlive') and (I < 60) do
    begin
      Sleep(500);
      I := I + 1;
    end;
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data: String;
begin
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
  begin
    Data := ExpandConstant('{localappdata}\Goldfang');
    if DirExists(Data) then
      if MsgBox('Also remove the companion''s data?' + #13#10 + #13#10 +
                'Your price history, settings and sharing id, in ' + Data + '.' + #13#10 +
                'Keep it if you might install Goldfang Companion again.' + #13#10 + #13#10 +
                'The Goldfang addon in World of Warcraft is not touched either way.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(Data, True, True, True);
  end;
end;
