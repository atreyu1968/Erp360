#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif
#ifdef Offline
  #define SetupSuffix "-Offline"
#else
  #define SetupSuffix ""
#endif
[Setup]
AppId={{A09D0770-CB46-463A-99A1-1D07C7E36001}
AppName=ERP360 Business Suite Local
AppVersion={#AppVersion}
AppPublisher=ERP360
DefaultDirName={localappdata}\ERP360 Distribution
DisableDirPage=yes
UsePreviousAppDir=no
DefaultGroupName=ERP360
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
MinVersion=10.0
WizardStyle=modern
SetupIconFile=ERP360.ico
WizardImageFile=wizard-large.bmp
WizardSmallImageFile=wizard-small.bmp
UninstallDisplayIcon={app}\ERP360.ico
Compression=lzma2
SolidCompression=yes
OutputBaseFilename=ERP360-Local-Setup-{#AppVersion}{#SetupSuffix}
UninstallDisplayName=ERP360 Local - Distribución
SetupLogging=yes
CloseApplications=no
RestartApplications=no
#ifdef Offline
InfoBeforeFile=ANTES_OFFLINE.txt
InfoAfterFile=DESPUES_OFFLINE.txt
#else
InfoBeforeFile=ANTES_DE_INSTALAR.txt
InfoAfterFile=DESPUES_DE_INSTALAR.txt
#endif

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; Flags: unchecked

[Files]
#ifdef Offline
Source: "payload\*"; DestDir: "{app}\payload-beta3-lab2"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "payload\COMPONENTS.json"; DestDir: "{app}"; Flags: ignoreversion
#else
Source: "payload\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif
Source: "ERP360.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "GUIA-PRIMEROS-PASOS.html"; DestDir: "{app}"; Flags: ignoreversion
#ifdef Offline
Source: "runtime\*"; DestDir: "{app}\payload-beta3-lab2\runtime"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "wheels\*"; DestDir: "{app}\payload-beta3-lab2\wheels"; Flags: ignoreversion recursesubdirs
Source: "offline_bootstrap.py"; DestDir: "{app}\payload-beta3-lab2"; Flags: ignoreversion
Source: "ABRIR_OFFLINE.bat"; DestDir: "{app}"; DestName: "ABRIR_CENTRO.bat"; Flags: ignoreversion
#else
Source: "ABRIR_CENTRO.bat"; DestDir: "{app}"; Flags: ignoreversion
#endif

[Icons]
Name: "{group}\ERP360 - Centro de Administración"; Filename: "{app}\ABRIR_CENTRO.bat"; WorkingDir: "{app}"; IconFilename: "{app}\ERP360.ico"
Name: "{userdesktop}\ERP360"; Filename: "{app}\ABRIR_CENTRO.bat"; WorkingDir: "{app}"; IconFilename: "{app}\ERP360.ico"; Tasks: desktopicon
Name: "{group}\ERP360 - Primeros pasos"; Filename: "{app}\GUIA-PRIMEROS-PASOS.html"; IconFilename: "{app}\ERP360.ico"
Name: "{group}\ERP360 - Desinstalar distribución"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\ABRIR_CENTRO.bat"; Description: "Abrir el Centro de Administración de ERP360"; Flags: postinstall nowait skipifsilent

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  Result := '';
#ifndef Offline
  if not Exec('py.exe', '-3.12 -c "import tkinter, venv, sqlite3"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
    Result := 'Instala Python 3.12 para Windows con el lanzador py y Tkinter antes de continuar.'
  else if ResultCode <> 0 then
    Result := 'No se encuentra Python 3.12 con Tkinter, venv y SQLite. Instálalo antes de continuar.';
#endif
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  Args, Target, Interpreter: String;
begin
  if CurStep = ssPostInstall then
  begin
    Target := ExpandConstant('{localappdata}\ERP360');
#ifdef Offline
    Interpreter := ExpandConstant('{app}\payload-beta3-lab2\runtime\python.exe');
    Args := '"' + ExpandConstant('{app}\payload-beta3-lab2\offline_bootstrap.py') + '" --target "' + Target + '"';
#else
    Interpreter := 'py.exe';
    Args := '-3.12 "' + ExpandConstant('{app}\deploy.py') + '" install --target "' + Target + '"';
#endif
    WizardForm.StatusLabel.Caption := 'Preparando el entorno ERP360 y verificando los datos. No cierre esta ventana.';
    if not ExecAndLogOutput(Interpreter, Args, ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, ResultCode, nil) then
      RaiseException('No se pudo ejecutar el instalador de ERP360. Consulte el registro de instalación.');
    if ResultCode <> 0 then
      RaiseException('ERP360 no pudo completar la instalación. Detenga los procesos ERP360 y revise el registro. Los datos no se eliminan.');
    if not FileExists(Target + '\active.json') then
      RaiseException('No se encuentra el manifiesto de la instalación.');
  end;
end;
