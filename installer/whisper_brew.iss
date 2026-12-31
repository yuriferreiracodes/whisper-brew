; Build with Inno Setup: ISCC.exe installer\whisper_brew.iss
; The result is dist\WhisperBrewSetup.exe

[Setup]
AppId={{7C0B8E0B-52C5-4B0E-9A53-5D2B1E6F4A10}
AppName=Whisper Brew
AppVersion=1.0.0
AppPublisher=Yuri Ferreira
AppPublisherURL=https://github.com/yuriferreiracodes/whisper-brew
DefaultDirName={localappdata}\Programs\Whisper Brew
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
; uv installs Python through a junction. Child processes inherit this guard, which would
; block it. The guard protects elevated setups, and this one never has admin rights.
RedirectionGuard=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; Smallest total with packages and the CPU model. NVIDIA PCs need about 4 GB.
ExtraDiskSpaceRequired=1000000000
AppMutex=Local\WhisperBrew
SourceDir=..
OutputDir=dist
OutputBaseFilename=WhisperBrewSetup
SetupIconFile=installer\whisper_brew.ico
UninstallDisplayIcon={app}\installer\whisper_brew.ico
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
en.Packages=Downloading Python and the app packages. This can take a few minutes...
pt.Packages=Baixando o Python e os pacotes do app. Isso pode levar alguns minutos...
es.Packages=Descargando Python y los paquetes de la aplicación. Puede tardar unos minutos...
en.PackagesFailed=The download did not finish. Check your connection and run this installer again. Details are in setup.log in the app folder.
pt.PackagesFailed=O download não terminou. Confira a internet e abra este instalador de novo. Os detalhes estão em setup.log, na pasta do app.
es.PackagesFailed=La descarga no terminó. Revisa la conexión y ejecuta este instalador de nuevo. Los detalles están en setup.log, en la carpeta de la aplicación.

[Files]
Source: "whisper_brew.py"; DestDir: "{app}"
Source: "art.py"; DestDir: "{app}"
Source: "clipboard.py"; DestDir: "{app}"
Source: "i18n.py"; DestDir: "{app}"
Source: "models.py"; DestDir: "{app}"
Source: "recorder.py"; DestDir: "{app}"
Source: "settings.py"; DestDir: "{app}"
Source: "wizard.py"; DestDir: "{app}"
Source: "start.vbs"; DestDir: "{app}"
Source: "README.md"; DestDir: "{app}"
Source: "installer\setup.ps1"; DestDir: "{app}\installer"
Source: "installer\requirements.txt"; DestDir: "{app}\installer"
Source: "installer\requirements-gpu.txt"; DestDir: "{app}\installer"
Source: "installer\whisper_brew.ico"; DestDir: "{app}\installer"

[Icons]
Name: "{userprograms}\Whisper Brew"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\start.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\installer\whisper_brew.ico"

[Registry]
; The app creates this value when the user chooses to start with Windows.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "WhisperBrew"; Flags: uninsdeletevalue

[Run]
Filename: "{sys}\wscript.exe"; Parameters: """{app}\start.vbs"""; Description: "{cm:LaunchProgram,Whisper Brew}"; Flags: postinstall nowait skipifsilent; Check: PackagesReady

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\setup-temp"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\model"
Type: filesandordirs; Name: "{app}\model.partial"
Type: filesandordirs; Name: "{app}\model-small"
Type: filesandordirs; Name: "{app}\model-small.partial"
Type: files; Name: "{app}\settings.json"
Type: files; Name: "{app}\whisper_brew.log"
Type: files; Name: "{app}\setup.log"

[Code]
var
  Ready: Boolean;

function PackagesReady: Boolean;
begin
  Result := Ready;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if CurStep <> ssPostInstall then
    Exit;
  WizardForm.StatusLabel.Caption := CustomMessage('Packages');
  WizardForm.ProgressGauge.Style := npbstMarquee;
  Ready := Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\installer\setup.ps1') + '"',
    ExpandConstant('{app}'), SW_SHOWNORMAL, ewWaitUntilTerminated, Code) and (Code = 0);
  WizardForm.ProgressGauge.Style := npbstNormal;
  if not Ready then
    SuppressibleMsgBox(CustomMessage('PackagesFailed'), mbError, MB_OK, IDOK);
end;
