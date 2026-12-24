# scripts — Công cụ quản lý repo và dữ liệu mẫu

| Script | Việc | Task |
|---|---|---|
| `create_issues.py` | Đọc bảng task trong `docs/quan-ly/ke-hoach-trien-khai.md`, tạo issue GitHub cho từng task | T0.6 |
| `import_lessons.py` | Chuẩn hóa bài học gốc của trung tâm vào `samples/_local/b<NN>-<mô-tả>/` | T1.2 |
| `build_solutions.py` | Tạo `dap-an.xlsx` cùng bố cục với đề bằng Excel thật (cần Excel trên máy) | T1.2 |
| `dump_workbook.py` | Xuất nội dung file Excel ra văn bản: giá trị, công thức, định dạng, trang in, **đề trong text box** | T1.2 – T1.4 |
| `build_ribbon_catalog.py` | Chuẩn hóa bảng mã lệnh Excel và dữ liệu UI Automation cho Web và Desktop | T6.10 |
| `evaluate_ai_authoring.py` | Đo chất lượng AI soạn hướng dẫn trên bộ bài nhóm (`data/ai_eval_set.json`), so các mô hình, xuất bảng điểm; khóa API nhập khi được hỏi | T5.8 |
| `measure_manual_authoring.py` | Đo luồng soạn thủ công (gợi ý từ đề/đáp án, tự kiểm) theo chỉ số của T5.8, in bảng cho báo cáo mục 5.2 | T8.6 |

Cách dùng chi tiết ghi ở đầu mỗi file. Quy trình tạo lại bộ bài mẫu: [docs/task/t1-3-ma-tran-ky-nang.md](../docs/task/t1-3-ma-tran-ky-nang.md#cách-tái-tạo-trên-máy-khác).

## Cập nhật danh mục lệnh Excel

Tải [excelcontrols.xlsx của Microsoft 365 Current Channel](https://github.com/OfficeDev/office-fluent-ui-command-identifiers/blob/main/Microsoft%20365/Current%20Channel/excelcontrols.xlsx) rồi chạy từ gốc repo.

```powershell
.venv\Scripts\python.exe scripts/build_ribbon_catalog.py <duong-dan-excelcontrols.xlsx>
.venv\Scripts\python.exe scripts/build_ribbon_catalog.py <duong-dan-excelcontrols.xlsx> --check
```

JSON sinh ra lưu URL, SHA-256 và vị trí theo thẻ, nhóm, menu cha. Bảng của Microsoft cung cấp mã lệnh và vị trí. Tên hiển thị lấy từ khảo sát UI Automation, tên phân tách từ mã và tên tiếng Việt trong [ribbon_uia.json](data/ribbon_uia.json). Giấy phép MIT của Microsoft đi kèm dữ liệu trong `excel_core/data`.

Để ghi nhận một menu trên Excel đang mở, chạy lệnh dưới đây rồi mở menu Gộp ô trong thời gian chờ. Công cụ ghi phiên bản, ngôn ngữ giao diện, tên, mã và lớp UI Automation của thành phần được chọn.

```powershell
.venv\Scripts\python.exe -m tutor_desktop.ribbon_probe MergeCenterMenu_Dropdown --menu --delay 5
```

Đưa tên, mã và menu cha đã đối chiếu vào `ribbon_uia.json`. Mục `verified` ghi phiên bản, build, ngôn ngữ và lệnh đã qua kiểm thử Desktop. Bộ chọn dùng dữ liệu đó cho lọc **Đã kiểm trên Excel**. Chạy lại công cụ sinh danh mục sau khi cập nhật.

Mục `screen_ids` ghép mã của nút tách trong bảng Microsoft với mã thật trên Ribbon (`InsertCellstMenu` → `InsertCellstMenu_Dropdown`). Bộ ghi thao tác, kịch bản lưu ra và Desktop cùng dùng bảng này; thiếu một cặp thì Desktop không tìm thấy nút. Không sửa tay `ribbon_catalog.json`: sửa `ribbon_uia.json` rồi sinh lại, kiểm bằng `--check`.
