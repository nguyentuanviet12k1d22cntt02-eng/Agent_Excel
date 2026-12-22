; Inno Setup 6: gói thư mục PyInstaller thành file cài đặt GiaSuExcel-Setup-<phiên bản>.exe (T7.10).
; Chạy qua build.ps1, script truyền vào AppVersion, AppDir (thư mục PyInstaller) và OutputDir.
;
; Cài cho từng người dùng (không cần quyền quản trị) vào %LOCALAPPDATA%\Programs\GiaSuExcel: app tự cập nhật
; được trên máy phòng thực hành mà không phải nhờ người quản trị nhập mật khẩu.

#ifndef AppVersion
  #error Truyền số phiên bản: ISCC /DAppVersion=0.2.0 ...
#endif
#ifndef AppDir
  #define AppDir "..\..\..\dist\desktop\GiaSuExcel"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\..\dist\desktop"
#endif

#define AppName "Gia sư Excel"
#define AppExe "GiaSuExcel.exe"

[Setup]
; AppId nhận diện app giữa các bản: không bao giờ đổi, nếu không bản mới sẽ cài thành một app khác.
AppId={{63AFBC79-6DD7-4028-8E74-C5F7972BF644}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Nhóm NCKH Gia sư Excel
VersionInfoVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\GiaSuExcel
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=GiaSuExcel-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
; App đang mở thì trình cài đặt đóng nó (Restart Manager) trước khi ghi đè file.
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Xóa thư viện của bản cũ để không sót file thừa (thư viện đổi tên, bị bỏ ở bản mới).
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#AppDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Link giasuexcel://record/<id> trên Web mở app đã cài (tutor_desktop/app_link.py). Ghi vào HKCU vì cài cho
; từng người dùng; gỡ app thì xóa khóa.
Root: HKCU; Subkey: "Software\Classes\giasuexcel"; ValueType: string; ValueName: ""; ValueData: "URL:{#AppName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\giasuexcel"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\giasuexcel\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"",0"
Root: HKCU; Subkey: "Software\Classes\giasuexcel\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""

[Run]
; Cài bằng tay: hỏi có mở app không. Cài im lặng (app tự cập nhật): mở lại app ngay.
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: WizardSilent
