; Windows kurulum dosyası. Yönetici izni istemez, yalnız bu kullanıcıya kurar.
[Setup]
AppId={{6B1F6E0C-6C0B-4E0B-9B57-3B7C1D2F8A41}
AppName=HES Planlayıcı
AppVersion={#Surum}
AppPublisher=open-energy-stud-o
DefaultDirName={localappdata}\Programs\HES Planlayici
DefaultGroupName=HES Planlayıcı
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=HES-Planlayici-Kurulum
SetupIconFile=simge.ico
UninstallDisplayIcon={app}\HES-Planlayici.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\HES-Planlayici\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\HES Planlayıcı"; Filename: "{app}\HES-Planlayici.exe"
Name: "{autodesktop}\HES Planlayıcı"; Filename: "{app}\HES-Planlayici.exe"

[Run]
Filename: "{app}\HES-Planlayici.exe"; Description: "Uygulamayı şimdi aç"; Flags: nowait postinstall skipifsilent
; Uygulamanın kendi başlattığı güncellemede kurulum bitince yeniden açılır
Filename: "{app}\HES-Planlayici.exe"; Flags: nowait; Check: YenidenAc

[Code]
function YenidenAc: Boolean;
begin
  Result := ExpandConstant('{param:YENIDENAC|0}') = '1';
end;

