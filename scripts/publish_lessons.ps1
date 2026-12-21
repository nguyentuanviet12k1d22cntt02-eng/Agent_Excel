# Đưa thư viện bài lên GitHub Releases cho Desktop không đăng nhập (học viên mở app là thấy bài).
#
# Xuất các bài đang phát hành trên Backend (lệnh `python -m tutor_backend export-lessons`) rồi tải lên bản phát
# hành cố định có tag `thu-vien-bai`. Desktop đọc
#   https://github.com/<repo>/releases/download/thu-vien-bai/catalog.json
# Bản phát hành này đánh dấu pre-release và không phải "latest", nên không lẫn với bản cài app
# (releases/latest/download/latest.json).
#
# CẢNH BÁO: repo là public. Mọi thứ tải lên (file đề, kịch bản, kết quả mong đợi của bài) ai cũng tải được.
# Chỉ đưa lên bài đã được phép công khai.
#
# Thư viện trên GitHub được thay bằng đúng các bài chọn lần này (-Code) hoặc mọi bài đang phát hành (-All).
#
# Chạy từ gốc repo, ở thư mục có dữ liệu Backend (apps\backend\storage hoặc .env), cần gh đã đăng nhập:
#   powershell -ExecutionPolicy Bypass -File scripts\publish_lessons.ps1 -All -DryRun
#   powershell -ExecutionPolicy Bypass -File scripts\publish_lessons.ps1 -Code b22-ham-tinh-tong
#   powershell -ExecutionPolicy Bypass -File scripts\publish_lessons.ps1 -All
param(
    [string[]]$Code = @(),
    [switch]$All,
    [switch]$DryRun,
    [string]$Tag = "thu-vien-bai",
    [string]$Python = ".venv\Scripts\python.exe"
)

# Không dùng "Stop": PowerShell 5.1 coi mọi dòng gh ghi ra stderr là lỗi dừng script. Mỗi lệnh gh đều kiểm
# $LASTEXITCODE ngay sau đó.
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if (-not $All -and $Code.Count -eq 0) {
    throw "Chọn bài cần đưa lên bằng -Code <mã bài> (lặp lại được), hoặc -All để đưa mọi bài đang phát hành."
}

$out = Join-Path ([System.IO.Path]::GetTempPath()) ("gia-su-thu-vien-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
$exportArgs = @("-m", "tutor_backend", "export-lessons", "--out", $out)
foreach ($c in $Code) { $exportArgs += @("--code", $c) }
& $Python @exportArgs
if ($LASTEXITCODE -ne 0) { throw "Xuất thư viện bài không thành công." }

$catalog = Get-Content (Join-Path $out "catalog.json") -Raw -Encoding utf8 | ConvertFrom-Json
$files = @("catalog.json")
foreach ($lesson in $catalog.lessons) { $files += @($lesson.starter_file, $lesson.script_file) }
if ($DryRun) {
    Write-Host "Chạy thử: không tải lên. File đã xuất ở $out"
    $files | ForEach-Object { Write-Host "  $_" }
    exit 0
}

$tags = gh release list --limit 200 --json tagName -q ".[].tagName"
if ($LASTEXITCODE -ne 0) { throw "Không đọc được danh sách bản phát hành (gh đã đăng nhập chưa?)." }
if ($tags -notcontains $Tag) {
    gh release create $Tag --title "Thư viện bài" --prerelease --latest=false `
        --notes "Bài cho Desktop không đăng nhập. Cập nhật bằng scripts/publish_lessons.ps1, không tải tay."
    if ($LASTEXITCODE -ne 0) { throw "Không tạo được bản phát hành $Tag." }
}

$paths = $files | ForEach-Object { Join-Path $out $_ }
gh release upload $Tag @paths --clobber
if ($LASTEXITCODE -ne 0) { throw "Tải file lên $Tag không thành công." }

# Bỏ file của bản phát hành cũ không còn trong catalog.json
$existing = gh release view $Tag --json assets -q ".assets[].name"
foreach ($name in $existing) {
    if ($files -notcontains $name) {
        gh release delete-asset $Tag $name --yes
        Write-Host "  bỏ file cũ $name"
    }
}
Write-Host "Đã đưa $($catalog.lessons.Count) bài lên bản phát hành $Tag."
