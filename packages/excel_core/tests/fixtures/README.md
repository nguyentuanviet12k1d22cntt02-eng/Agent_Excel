# File Excel dùng cho test `excel_core`

Bài **do nhóm tự soạn, số liệu giả**, được phép công khai. Bố cục (tên sheet, địa chỉ ô) theo 2 kịch bản viết tay [b09](../../../../docs/kich-ban-tay/b09-du-lieu-dang-so.md) và [b22](../../../../docs/kich-ban-tay/b22-ham-tinh-tong.md), để chạy được kịch bản mẫu trong `schemas/tutor-script/v1/examples/` trên CI. Bài gốc của trung tâm nằm trong `samples/_local/`, không lên git.

| Thư mục | Sheet làm bài | Nội dung |
|---|---|---|
| `b09/` | `2. Bang_Ke_Ban_Hang` | Bảng chính B9:I14 (cột H có công thức `=F*G`), bảng số liệu thô B17:I22. Đáp án: Số lượng Comma Style 0 số lẻ, Đơn giá và Thành tiền `#,##0.00`, Tỉ lệ `0.000`, căn phải |
| `b22/` | `Bài 01` | Tiền Bún/Thịt/Cá C9:E19. Đáp án: `=SUM(C9:E9)` sao chép xuống F9:F19, dòng TỔNG CỘNG C20:F20 |
| `b14/` | `Bang_Diem` | Bảng điểm (tự soạn cho T5.5). Đáp án: gộp A1:E1, tiêu đề đậm cỡ 14, dòng tiêu đề cột đậm + tô nền + căn giữa, kẻ viền cả bảng |
| `b16/` | `Bai 01` | Danh sách nhân viên (tự soạn cho T5.5). Đáp án: sắp xếp theo Lương giảm dần, giữ nguyên từng dòng |

Dựng lại (cần Windows có Excel, vì file đáp án phải được Excel tính và lưu để có giá trị của công thức; `--only b14 b16` để dựng một số bài):

```powershell
.venv\Scripts\python packages\excel_core\tests\fixtures\build_fixtures.py
```

## Bộ mẫu thao tác cấu trúc (T5.9, T7.7)

`quy-trinh/` chứa các cặp `de.xlsx` và `dap-an.xlsx` cho nhóm A, B. Dữ liệu được tự soạn. Đề nằm trong hộp văn bản. Đáp án được Excel thực hiện và lưu qua COM. Định nghĩa chung cho bộ dựng và kiểm thử nằm trong `procedure_cases.json`. Hai biến thể của B08 dùng thư mục `b08-30/` và `b08-31/`.

Dựng lại trong một phiên Excel riêng và xuất bằng chứng đối chiếu từng thao tác với mô phỏng:

```powershell
.venv\Scripts\python packages\excel_core\tests\fixtures\build_procedure_fixtures.py --report "Làm việc/ket-qua/g2/x01.json"
```

Thêm `--only A47 B10` để chỉ dựng các trường hợp đó.

## Bộ dữ liệu thử của trình soạn thủ công (T6.9)

`authoring/<nhóm>/` có 8 nhóm bài theo ma trận nghiệm thu trong [kế hoạch xây dựng lại trình soạn](../../../../docs/quan-ly/ke-hoach-xay-dung-lai-soan-thu-cong.md): địa chỉ ô và nhiều trang tính, nhập liệu và định dạng, công thức, cấu trúc, sắp xếp và lọc, trang in, biểu đồ, quan sát và tương tác. Mỗi nhóm có `de.xlsx`, `dap-an.xlsx`, bài làm đúng `dung.xlsx` và ít nhất hai bài làm sai `sai-<lỗi>.xlsx`. Điều kiện kiểm chứng và mã lỗi mong đợi của từng bài làm ghi trong `authoring_cases.json`, test ở `tests/test_authoring_fixtures.py`. Số liệu giả, do nhóm tự soạn.

Dựng lại (nhóm `cong-thuc` cần Excel để có giá trị đã tính của công thức; `--only cong-thuc` để dựng một nhóm):

```powershell
.venv\Scripts\python packages\excel_core\tests\fixtures\build_authoring_fixtures.py
```
