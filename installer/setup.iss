; Inno Setup recipe of dist\Better-Outlast-Presence-Setup.exe. tools\build_installer.py builds it: it puts the
; program and Python's official embeddable package (python.org, SHA-256 checked) in build\stage, then runs ISCC
; on this file.
;
; It installs for the current user, without administrator rights, in %LOCALAPPDATA%\Programs\Better Outlast
; Presence. Run again, it updates: the running copy stops first, and config.json and stats.json are kept. The game
; is never touched.
;
; There is no uninstaller program, on purpose: antivirus software holds back an .exe nobody signed and few people
; have. Windows runs uninstall.bat instead, which only needs Windows itself and the Python that came along.

#define AppName "Better Outlast Presence"
#define Repository "https://github.com/TheUnknownMurda/Better-Outlast-Presence"
#ifndef AppVersion
  #error AppVersion is missing: build with tools\build_installer.py
#endif
#ifndef Stage
  #define Stage SourcePath + "..\build\stage"
#endif
#ifndef SizeKB
  #define SizeKB "0"
#endif
#ifndef OutputFolder
  #define OutputFolder SourcePath + "..\dist"
#endif

; tools\build_installer.py --test: everything goes in the folder given by /DIR, shortcuts included, and Windows
; does not list it among its apps. BETTER_OUTLAST_UNINSTALL_KEY gives its key to uninstall.bat
#ifdef TestBuild
  #define AppId "Better Outlast Presence test build"
  #define StartMenu "{app}\test\start menu"
  #define Startup "{app}\test\startup"
  #define Desktop "{app}\test\desktop"
  #define UninstallKey "Software\Better Outlast Presence test build"
#else
; Tells Windows it is the same program from one version to the next: never change it
  #define AppId "{{17D8F17A-1825-4CC2-AC0E-63CE1C15AB49}"
  #define StartMenu "{autoprograms}\" + AppName
  #define Startup "{userstartup}"
  #define Desktop "{autodesktop}"
  #define UninstallKey "Software\Microsoft\Windows\CurrentVersion\Uninstall\" + AppName
#endif

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=TheUnknownMurda
AppPublisherURL=https://github.com/TheUnknownMurda
AppSupportURL={#Repository}/issues
AppUpdatesURL={#Repository}/releases/latest
VersionInfoVersion={#AppVersion}
VersionInfoDescription={#AppName} Setup
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
DisableWelcomePage=no
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
ShowLanguageDialog=no
; Dark like the console. The pictures are drawn by tools\make_installer_images.py
WizardStyle=modern dark hidebevels
WizardBackColor=#0a120d
WizardImageFile=wizard-*.png
WizardSmallImageFile=small-*.png
SetupIconFile=icon.ico
Uninstallable=no
; In the temporary folder, to understand a problem a user tells about
SetupLogging=yes
OutputDir={#OutputFolder}
OutputBaseFilename=Better-Outlast-Presence-Setup
Compression=lzma2/max
SolidCompression=yes
[Languages]
; Windows' own language picks one. English comes first: it is for everyone the others do not suit
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
en.WelcomeLabel2=This will install [name/ver] on your computer.%n%nYour Discord profile will show what you are doing in The Outlast Trials: the trial, its difficulty, your group, how long you have been at it and how it ended.%n%nIt only reads the log the game writes. Nothing in the game is changed.
fr.WelcomeLabel2=Cet assistant va installer [name/ver] sur votre ordinateur.%n%nVotre profil Discord montrera ce que vous faites dans The Outlast Trials : l'épreuve, sa difficulté, votre groupe, depuis combien de temps vous y êtes et comment elle s'est terminée.%n%nLe programme lit seulement le journal écrit par le jeu. Rien n'est modifié dans le jeu.
en.WizardSelectTasks=How should it start?
fr.WizardSelectTasks=Comment doit-il démarrer ?
en.SelectTasksDesc=You can change your mind later by running this installer again.
fr.SelectTasksDesc=Vous pourrez changer d'avis plus tard en relançant cet installateur.
en.SelectTasksLabel2=Choose what suits you, then click Install.
fr.SelectTasksLabel2=Choisissez ce qui vous convient, puis cliquez sur Installer.
en.FinishedLabel=[name] is installed.%n%nStart The Outlast Trials with the Discord app open: the card shows up by itself. If it does not, open "Check that everything works" in the Start menu.%n%nIts icon is next to the clock, behind the ^ arrow at first. Right-click it to hide your card or to quit.
fr.FinishedLabel=[name] est installé.%n%nLancez The Outlast Trials avec l'application Discord ouverte : la carte apparaît toute seule. Si ce n'est pas le cas, ouvrez « Vérifier que tout marche » dans le menu Démarrer.%n%nSon icône est près de l'horloge, d'abord derrière la flèche ^. Un clic droit dessus permet de cacher votre carte ou de quitter.

[CustomMessages]
en.StartupTask=Start with Windows, as an icon next to the clock (recommended: it waits for the game, using next to nothing)
fr.StartupTask=Démarrer avec Windows, en icône près de l'horloge (conseillé : il attend le jeu sans presque rien consommer)
en.DesktopTask=Put a shortcut on the desktop
fr.DesktopTask=Mettre un raccourci sur le Bureau
en.OpenNow=Open the observation console now
fr.OpenNow=Ouvrir la console d'observation maintenant
en.ShortcutBackground=Run in the background
fr.ShortcutBackground=Lancer en arrière-plan
en.ShortcutStop=Stop
fr.ShortcutStop=Arrêter
en.ShortcutDoctor=Check that everything works
fr.ShortcutDoctor=Vérifier que tout marche
en.ShortcutSettings=Settings
fr.ShortcutSettings=Réglages
en.ShortcutReadme=Instructions
fr.ShortcutReadme=Mode d'emploi
en.StillRunning={#AppName} is running and could not be stopped. Close it, then try again.
fr.StillRunning={#AppName} est ouvert et n'a pas pu être arrêté. Fermez-le, puis réessayez.

[Tasks]
Name: "startup"; Description: "{cm:StartupTask}"
Name: "desktop"; Description: "{cm:DesktopTask}"; Flags: unchecked

[InstallDelete]
; What an older version left. config.json, stats.json and unknown_trials.txt are yours: they stay
Type: files; Name: "{app}\*.py"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\python"
; Unticked while updating, or renamed by another language
Type: files; Name: "{#Startup}\{#AppName}.lnk"
Type: files; Name: "{#Desktop}\{#AppName}.lnk"
Type: filesandordirs; Name: "{#StartMenu}"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Registry]
; What Windows shows in its list of apps, and where uninstall.py finds the shortcuts
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: string; ValueName: "DisplayName"; ValueData: "{#AppName}"; Flags: deletekey
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: string; ValueName: "DisplayVersion"; ValueData: "{#AppVersion}"
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: string; ValueName: "DisplayIcon"; ValueData: "{app}\icon.ico"
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: string; ValueName: "Publisher"; ValueData: "TheUnknownMurda"
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: string; ValueName: "URLInfoAbout"; ValueData: "{#Repository}"
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: string; ValueName: "InstallLocation"; ValueData: "{app}"
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: dword; ValueName: "EstimatedSize"; ValueData: "{#SizeKB}"
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: dword; ValueName: "NoModify"; ValueData: "1"
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: dword; ValueName: "NoRepair"; ValueData: "1"
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: string; ValueName: "UninstallString"; ValueData: """{cmd}"" /d /c """"{app}\uninstall.bat"""""
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: string; ValueName: "QuietUninstallString"; ValueData: """{cmd}"" /d /c """"{app}\uninstall.bat"" --yes"""
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: string; ValueName: "StartMenuFolder"; ValueData: "{#StartMenu}"
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: string; ValueName: "StartupLink"; ValueData: "{#Startup}\{#AppName}.lnk"
Root: HKCU; Subkey: "{#UninstallKey}"; ValueType: string; ValueName: "DesktopLink"; ValueData: "{#Desktop}\{#AppName}.lnk"

[Icons]
Name: "{#StartMenu}\{#AppName}"; Filename: "{app}\python\python.exe"; Parameters: """{app}\main.py"""; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"
Name: "{#StartMenu}\{cm:ShortcutBackground}"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\main.py"" --background"; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"
Name: "{#StartMenu}\{cm:ShortcutStop}"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\main.py"" --stop"; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"
Name: "{#StartMenu}\{cm:ShortcutDoctor}"; Filename: "{app}\python\python.exe"; Parameters: """{app}\main.py"" --doctor"; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"
Name: "{#StartMenu}\{cm:ShortcutSettings}"; Filename: "{sys}\notepad.exe"; Parameters: """{app}\config.json"""
Name: "{#StartMenu}\{cm:ShortcutReadme}"; Filename: "{#Repository}#readme"
Name: "{#Desktop}\{#AppName}"; Filename: "{app}\python\python.exe"; Parameters: """{app}\main.py"""; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"; Tasks: desktop
; The same shortcut as "main.py --startup on", so that either can undo the other
Name: "{#Startup}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\main.py"" --background"; WorkingDir: "{app}"; IconFilename: "{app}\icon.ico"; Tasks: startup

[Run]
; Through its shortcut, which gives the window its icon
Filename: "{#StartMenu}\{#AppName}.lnk"; Description: "{cm:OpenNow}"; Flags: shellexec nowait postinstall skipifsilent
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\main.py"" --background"; WorkingDir: "{app}"; Flags: nowait skipifnotsilent; Check: Resumes

[Code]
var
  WasRunning, Offered: Boolean;

function Running: Boolean;
begin
  Result := CheckForMutexes(ExpandConstant('{%BETTER_OUTLAST_INSTANCE|BetterOutlastPresence}'));
end;

// An update without questions leaves things as they were: running if it was.
function Resumes: Boolean;
begin
  Result := WasRunning or WizardIsTaskSelected('startup');
end;

// The last page offers to open the console. Without it, the copy without a window starts at once.
function NextButtonClick(CurPageID: Integer): Boolean;
var
  ResultCode: Integer;
begin
  Result := True;
  if (CurPageID = wpFinished) and not WizardSilent and Resumes
     and not ((WizardForm.RunList.Items.Count > 0) and WizardForm.RunList.Checked[0]) then
    Exec(ExpandConstant('{app}\python\pythonw.exe'), ExpandConstant('"{app}\main.py" --background'), ExpandConstant('{app}'),
         SW_SHOWNORMAL, ewNoWait, ResultCode);
end;

// The running copy stops before its files are replaced.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  Result := '';
  WasRunning := Running;
  if WasRunning and FileExists(ExpandConstant('{app}\main.py')) then
  begin
    Exec(ExpandConstant('{app}\python\pythonw.exe'), ExpandConstant('"{app}\main.py" --stop'), ExpandConstant('{app}'),
         SW_HIDE, ewWaitUntilTerminated, ResultCode);
    if Running then
      Result := CustomMessage('StillRunning');
  end;
end;

// An update offers what is there now, whether an installer put it there or "main.py --startup on".
procedure Offer(Task, Link: String);
begin
  if FileExists(ExpandConstant(Link)) then
    WizardSelectTasks(Task)
  else
    WizardSelectTasks('!' + Task);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectTasks then
  begin
    // There is no "ready to install" page after this one.
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
    if not Offered and FileExists(ExpandConstant('{app}\main.py')) and (ExpandConstant('{param:TASKS|}') = '') then
    begin
      Offer('startup', '{#Startup}\{#AppName}.lnk');
      Offer('desktop', '{#Desktop}\{#AppName}.lnk');
    end;
    Offered := True;
  end;
end;
