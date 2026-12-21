# T7.10 — Đóng gói Desktop: PyInstaller (thư mục) → tự kiểm → Inno Setup (file cài đặt).
# Chạy từ gốc repo:
#   powershell -ExecutionPolicy Bypass -File apps\desktop\packaging\build.ps1
#   powershell -ExecutionPolicy Bypass -File apps\desktop\packaging\build.ps1 -SkipInstaller   # chỉ thư mục .exe
# Kết quả: dist\desktop\GiaSuExcel\GiaSuExcel.exe và dist\desktop\GiaSuExcel-Setup-<phiên bản>.exe
param(
    [string]$Python = "",
    [string]$Iscc = "",
    [switch]$SkipInstaller
)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$root = (Resolve-Path (Join-Path $here "..\..\..")).Path
$dist = Join-Path $root "dist\desktop"
$work = Join-Path $root "build\desktop"

if (-not $Python) { $Python = Join-Path $root ".venv\Scripts\python.exe" }
if (-not (Test-Path $Python) -and -not (Get-Command $Python -ErrorAction SilentlyContinue)) {
    Write-Host "Không thấy Python ở $Python. Tạo .venv trước (xem README gốc) hoặc truyền -Python."
    exit 1
}

$version = (& $Python -c "import tutor_desktop; print(tutor_desktop.__version__)").Trim()
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Đóng gói Gia sư Excel $version"

& $Python -m PyInstaller --noconfirm --clean --distpath $dist --workpath $work (Join-Path $here "gia-su-excel.spec")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$exe = Join-Path $dist "GiaSuExcel\GiaSuExcel.exe"
$test = Start-Process -FilePath $exe -ArgumentList "--self-test" -Wait -PassThru
if ($test.ExitCode -ne 0) {
    $log = Join-Path $env:LOCALAPPDATA "Gia sư Excel\logs\desktop.log"
    Write-Host "Tự kiểm bản đóng gói KHÔNG đạt (mã thoát $($test.ExitCode)). Cuối log $log :"
    if (Test-Path $log) { Get-Content $log -Encoding utf8 -Tail 20 }
    exit 1
}
Write-Host "Tự kiểm bản đóng gói: đạt"

if ($SkipInstaller) { exit 0 }

if (-not $Iscc) {
    $candidates = @(
        (Get-Command "ISCC.exe" -ErrorAction SilentlyContinue).Source,
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    )
    $Iscc = $candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}
if (-not $Iscc) {
    Write-Host "Chưa cài Inno Setup 6. Cài bằng: winget install JRSoftware.InnoSetup (hoặc truyền -Iscc)."
    exit 1
}

& $Iscc "/DAppVersion=$version" "/DAppDir=$(Join-Path $dist 'GiaSuExcel')" "/DOutputDir=$dist" `
    (Join-Path $here "installer.iss")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Đã tạo $(Join-Path $dist "GiaSuExcel-Setup-$version.exe")"
