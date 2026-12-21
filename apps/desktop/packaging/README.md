# packaging — Đóng gói, phát hành và tự cập nhật Desktop (T7.10)

| File | Việc |
|---|---|
| `gia-su-excel.spec` | PyInstaller: đóng gói thành thư mục `dist\desktop\GiaSuExcel\` (kèm lược đồ, danh mục JSON, ảnh mascot, DLL UIA) |
| `launcher.py` | Điểm vào của `GiaSuExcel.exe` |
| `installer.iss` | Inno Setup 6: gói thư mục trên thành `GiaSuExcel-Setup-<phiên bản>.exe` |
| `build.ps1` | Chạy lần lượt PyInstaller → `GiaSuExcel.exe --self-test` → Inno Setup |
| `make_manifest.py` | Sinh `latest.json` (phiên bản, bản tối thiểu, địa chỉ tải, SHA-256, ghi chú) |
| `minimum-version.txt` | Bản thấp nhất còn dùng được; bản thấp hơn bị buộc cập nhật |
| `../../../.github/workflows/release-desktop.yml` | Push tag `v<phiên bản>` thì build và tạo GitHub Release |

## Tải và cài trên máy mới

Link tải bản mới nhất (không đổi giữa các bản):
**https://github.com/nguyentuanviet12k1d22cntt02-eng/Agent_Excel/releases/latest/download/GiaSuExcel-Setup.exe**

Mở file tải về để cài. Lần đầu Windows SmartScreen có thể báo "Windows protected your PC": bấm *More info* →
*Run anyway*. Cài xong có lối tắt **Gia sư Excel** trong Start menu. Máy cần có Excel. Mở app là thấy thư viện
bài, không cần đăng nhập (bài giảng viên đưa lên bằng `scripts/publish_lessons.ps1`, xem
[README Desktop](../README.md#thư-viện-bài-mở-app-là-học-không-đăng-nhập)). Nút **Đăng nhập** ở chân màn hình
(giảng viên, học viên lớp thực nghiệm) cần địa chỉ Backend (máy khác trong mạng LAN thì nhập IP của máy chạy Backend, ví dụ
`http://192.168.1.10:8000`).

## Cách tự cập nhật hoạt động

```
Giảng viên/nhóm: tăng __version__ → merge → git tag v0.2.0 → push tag
GitHub Actions:  build.ps1 → make_manifest.py → GitHub Release v0.2.0
                 (GiaSuExcel-Setup-0.2.0.exe + latest.json)
Máy học viên:    mở app → đọc releases/latest/download/latest.json (≤ 5 giây)
                 → có bản mới: hộp thoại "Cập nhật ngay / Để sau"
                 → tải file cài đặt, kiểm SHA-256 → chạy Setup /SILENT, app thoát
                 → Inno Setup ghi đè, mở lại app bản mới
```

- **Cài cho từng người dùng** vào `%LOCALAPPDATA%\Programs\GiaSuExcel`, không cần quyền quản trị, nên app tự
  cập nhật được trên máy phòng thực hành.
- **Mất mạng hoặc GitHub lỗi**: app ghi log rồi chạy tiếp bản đang có, không chặn học viên.
- **Bản bắt buộc**: bản đang dùng thấp hơn `minimum_version` thì hộp thoại chỉ còn "Cập nhật ngay" hoặc "Thoát".
  Tăng `minimum-version.txt` khi bản cũ không còn chạy đúng với Backend hoặc lược đồ kịch bản (ví dụ lên
  `schemas/tutor-script/v2/`).
- **An toàn**: chỉ tải qua HTTPS; file tải về có SHA-256 khác `latest.json` thì bị xóa, không chạy.
- Chạy từ mã nguồn (`python -m tutor_desktop`) thì **không** kiểm tra cập nhật.
- Log của bản đóng gói: `%LOCALAPPDATA%\Gia sư Excel\logs\desktop.log`.

## Build trên máy mình

Cần `.venv` ở gốc repo (xem [README gốc](../../../README.md#bắt-đầu)) và Inno Setup 6
(`winget install JRSoftware.InnoSetup`).

```powershell
powershell -ExecutionPolicy Bypass -File apps\desktop\packaging\build.ps1                  # thư mục .exe + file cài đặt
powershell -ExecutionPolicy Bypass -File apps\desktop\packaging\build.ps1 -SkipInstaller   # chỉ thư mục .exe
```

Script dừng nếu `GiaSuExcel.exe --self-test` không đạt (thiếu lược đồ, danh mục, ảnh, DLL) và in cuối log.

## Phát hành một bản mới

1. Trên nhánh task: tăng `__version__` trong `apps/desktop/src/tutor_desktop/__init__.py` (ví dụ `0.2.0`). Nếu bản
   cũ không dùng tiếp được thì sửa cả `minimum-version.txt`. Merge vào `main` như mọi PR.
2. Trên `main` đã cập nhật, gắn tag có chú thích; nội dung tag là ghi chú thay đổi học viên sẽ thấy (Markdown):

   ```powershell
   git tag -a v0.2.0 -m "- Gợi ý theo tín hiệu khi học viên làm sai nhiều lần" -m "- Sửa khung chỉ dẫn lệch ở màn hình 125%"
   ```

   ```powershell
   git push origin v0.2.0
   ```

3. Xem workflow **Phát hành Desktop** trên tab Actions. Tag khác `__version__` thì workflow báo lỗi, không phát
   hành. Xong thì Release `v0.2.0` có file cài đặt và `latest.json`; app trên máy học viên thấy bản mới ở lần
   mở tiếp theo.

Muốn thử build trên GitHub mà không phát hành: tab Actions → **Phát hành Desktop** → *Run workflow*; file cài
đặt nằm trong artifact của lần chạy.

**Không xóa hay sửa** Release đã phát hành: phát hành bản mới số lớn hơn. Bản nháp và bản *pre-release* không
được app coi là bản mới nhất.

## Thử luồng cập nhật mà không phát hành

Đặt `TUTOR_UPDATE_MANIFEST_URL` trỏ tới một `latest.json` khác thì app (kể cả chạy từ mã nguồn) đọc file đó:

```powershell
$env:TUTOR_UPDATE_MANIFEST_URL = "http://127.0.0.1:8765/latest.json"; .venv\Scripts\python -m tutor_desktop
```

`installer_url` trong file vẫn phải là HTTPS.

## Còn lại

- **Chưa ký số file `.exe`**: Windows SmartScreen cảnh báo "Windows protected your PC" ở lần cài đầu (bấm
  *More info* → *Run anyway*). Lần tự cập nhật sau đó chạy im lặng. Muốn hết cảnh báo cần chứng chỉ ký mã.
- Tiêu chí T7.10: chạy bộ cài trên ít nhất 2 máy khác máy phát triển (chưa có Python).
