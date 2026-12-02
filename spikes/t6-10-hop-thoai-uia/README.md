# Spike S2 — Hộp thoại Excel qua UI Automation (GĐ6 bước 6.1)

**Mục tiêu:** trả lời câu hỏi của [kế hoạch xây dựng lại trình soạn](../../docs/quan-ly/ke-hoach-xay-dung-lai-soan-thu-cong.md) bước 6.1:
Desktop có mở, nhận diện và **khoanh đúng từng điều khiển** trong các hộp thoại của môn học không: Format Cells
(các tab Number, Alignment, Border, Fill), Sort, Page Setup, Insert Chart. Kết quả là danh mục
[`excel_core/data/dialogs.json`](../../packages/excel_core/src/excel_core/data/dialogs.json) cho bước 6.2–6.3.

**Chạy** (mở một phiên Excel riêng bằng `DispatchEx`, đặt **ngoài màn hình**, mở hộp thoại bằng UIA Invoke như người
dùng bấm, không giả lập bàn phím hay chuột; xong thì đóng và dừng đúng tiến trình đó):

```powershell
.venv\Scripts\python spikes\t6-10-hop-thoai-uia\spike_dialogs.py   # dò điều khiển từng tab, ~1 phút
cd spikes\t6-10-hop-thoai-uia; ..\..\.venv\Scripts\python check_catalog.py   # kiểm cả danh mục, ~2 phút
```

Kết quả thô: `ket-qua-hop-thoai.json` (cây điều khiển từng tab), `ket-qua-kiem-danh-muc.json` (từng điều khiển của
danh mục: tìm thấy không, khung so với hộp thoại, thời gian tìm).

## Kết quả (01/12/2026, Excel 16.0 build 20326, giao diện tiếng Anh 1033, Windows vùng Việt Nam)

### 1. Mở và nhận diện hộp thoại — **được cả 4**

| Hộp thoại | Nút mở (idMso, thẻ) | Lớp cửa sổ | Tab | Hiện sau |
|---|---|---|---|---|
| Format Cells | `FormatCellsNumberDialog` (Home, nút mở rộng nhóm Number) | `bosa_sdm_XL9` | Number, Alignment, Font, Border, Fill, Protection | 205–330 ms |
| Sort | `SortDialog` (Data) | `NUIDialog` | — | 155–280 ms |
| Page Setup | `PageSetupPageDialog` (Page Layout, nút mở rộng nhóm Page Setup) | `bosa_sdm_XL9` | Page, Margins, Header/Footer, Sheet | 355–415 ms |
| Insert Chart | `ChartInsertGalleryNew` (Insert, Recommended Charts) | `NUIDialog` | Recommended Charts, All Charts | 205–210 ms |

- Tiêu đề cửa sổ đúng tên hộp thoại; hai họ lớp: hộp thoại cũ `bosa_sdm_XL9`, hộp thoại kiểu mới `NUIDialog`
  (điều khiển lớp `NetUI*`). Cả hai đọc bằng UIA như nhau.
- **Page Setup không thuộc cửa sổ Excel đang mở**: chủ sở hữu gốc (`GA_ROOTOWNER`) là một cửa sổ `XLMAIN` khác của
  cùng tiến trình, không phải `Application.Hwnd`. Ba hộp thoại còn lại thuộc đúng `Application.Hwnd`. Hàm
  `dialog_hwnd` hiện có của Desktop lọc theo chủ sở hữu gốc nên **sẽ không thấy Page Setup**: bước 6.2 phải lọc
  theo tiến trình (PID) + lớp + tiêu đề.
- Chọn tab bằng `SelectionItemPattern.Select()` được; tab đang chọn đọc lại đúng (`IsSelected`). Hộp thoại
  `bosa_sdm_XL9` dựng lại điều khiển khi đổi tab (điều khiển của tab khác không còn trong cây).
- Đóng bằng nút Cancel (Invoke trong luồng phụ) được cả 4, 95–490 ms.

### 2. Điều khiển trong hộp thoại — **tìm được theo loại + tên, không có AutomationId**

- Không điều khiển nào có AutomationId (trừ vài ô sửa số kiểu `EDTBX` mang mã số nội bộ). Tên hiển thị rõ:
  ô chọn, danh sách, ô sửa **mang tên của nhãn đứng trước** (`Category:`, `Horizontal:`, `Rows to repeat at top:`),
  nút, ô đánh dấu, nút chọn mang chữ trên nó.
- Nhãn (`TextControl`) trùng tên với điều khiển của nó: **phải tìm theo loại + tên**, không tìm theo tên không.
- **Tên trùng** trong một tab: Border có `None` vừa là kiểu đường (RadioButton) vừa là nút đặt sẵn (Button);
  Insert Chart có `Line`, `Pie` vừa là loại biểu đồ (trong danh sách `Chart Types`) vừa là kiểu con. Phân biệt bằng
  loại, bằng vùng chứa (`within`) và lần xuất hiện (`nth`).
- **Tên đổi theo trạng thái**: nút màu ghi cả màu đang chọn (`Color Automatic`, `Color Black`,
  `Pattern Color Automatic`) → so tiền tố.
- **Điều khiển hiện sau thao tác**: chọn Currency mới có `Decimal places:`, `Symbol:`, `Negative numbers:`; chọn
  Date mới có `Type:` (danh sách), chọn Custom thì `Type:` là ô sửa; bấm Add Level mới có dòng `Then by`.
- Danh sách mã định dạng hiện theo vùng của Windows (`120,00 ₫`, `#.##0,00`, `14/03/2012`), như T2.4 đã thấy: không
  dùng chữ trong hộp thoại để chấm, chấm bằng COM như hiện nay.

### 3. Kiểm cả danh mục trên Excel thật — **136/136 điều khiển**

`check_catalog.py` mở từng hộp thoại, chọn từng tab, làm thao tác `after`, rồi tìm mọi điều khiển đúng quy tắc của
danh mục (`type` + `uia_names`, `match`, `within`, `nth`):

| Hộp thoại | Tab tìm thấy | Điều khiển tìm thấy |
|---|---|---|
| Format Cells | 6/6 | 73/73 |
| Sort | — | 13/13 |
| Page Setup | 4/4 | 34/34 |
| Insert Chart | 2/2 | 16/16 |

Khung (so với góc hộp thoại) đúng chỗ, kích thước hợp lý (ví dụ Currency `[23, 111, 122, 13]`, danh sách Category
`[23, 85, 122, 264]`, kiểu con Line `[165, 80, 56, 56]`). Thời gian tìm một điều khiển: trung vị 132 ms, chậm nhất
458 ms.

- **Duyệt cả cây thì tab Font rất chậm** (6,9 s cho nút màu chữ): danh sách tên phông có ~1.500 mục. Khi tìm điều
  khiển không phải mục danh sách thì **không đi vào `ListControl`, `MenuControl`** → về dưới 0,5 s. Không được bỏ
  qua `DataGridControl` (các ô chọn của Sort nằm trong đó).

### 4. Mục con trong menu thư viện hàm và menu chuột phải (bước 6.4)

`spike_menus.py` (kết quả thô `ket-qua-menu.json`):

- **Menu thư viện hàm** (thẻ Formulas: Math & Trig, Logical, Text, Date & Time, Lookup & Reference): nút là
  `MenuItemControl` có ExpandCollapse, AutomationId = idMso (`FunctionsMathTrigInsertGallery`…). Mở ra thì
  các hàm là `ListItemControl` tên đúng tên hàm (`SUM`), nằm **ngay dưới nút** (độ sâu 4) — đúng cách Desktop
  đã tìm mục menu Ribbon. Danh sách dài: SUM, VLOOKUP nằm ngoài khung (`IsOffscreen`), phải cuộn; Desktop đã
  có cách chỉ vào danh sách để cuộn.
- **Menu chuột phải của ô**: cửa sổ popup riêng lớp `Net UI Tool Window`; trong cây UIA là `MenuControl` tên
  `Context Menu` nằm **dưới cửa sổ XLMAIN** của Excel (không ở gốc), các mục là `MenuItemControl`
  (`Format Cells...`, `Insert...`, `Delete...`…). Không có nút mở trên Ribbon nên tìm thẳng menu đang mở.
- **Chế độ ghi nhận của giảng viên**: `python -m tutor_desktop.ribbon_probe --record <nút mở menu>` đọc các mục
  đang hiện và gộp vào `ribbon_catalog.json` (mã mục = tiền tố + tên, `uia_names` theo ngôn ngữ giao diện,
  một lần kiểm trong `verified`). `record_menus.py` chạy chế độ này trên phiên Excel riêng: **204 mục** của 5 menu
  thư viện hàm và **19 mục** menu chuột phải của ô. Phím Menu gửi vào lưới ô đôi khi bị bỏ qua ngay sau khi
  đóng menu Ribbon: gửi lại tới khi menu hiện.

## Kết luận

1. **Làm `guide: dialog` ở bước 6.2: có.** Desktop tìm cửa sổ hộp thoại theo tiến trình + lớp + tiêu đề, chuyển
   sang UIA, chọn tab theo tên, tìm điều khiển theo loại + tên với các quy tắc của danh mục, lấy
   `BoundingRectangle` để khoanh. Tìm lại mỗi lần cần vẽ (khung đổi khi đổi tab, khi điều khiển hiện sau thao tác).
2. **Danh mục** [`dialogs.json`](../../packages/excel_core/src/excel_core/data/dialogs.json): 4 hộp thoại, 12 tab,
   136 điều khiển, nhãn tiếng Việt cho trình soạn, đọc qua `excel_core.dialog_catalog`; Web đọc qua `@excel-data`
   (theo D5, chưa cần `/catalog/dialogs`).
3. Lời dẫn chỉ tới điều khiển bằng **tên Excel hiện** (đổi theo ngôn ngữ giao diện), không dùng nhãn tiếng Việt của
   trình soạn làm tên để tìm.
4. Bước 6.2 sửa `dialog_hwnd` (lọc theo PID thay cho chủ sở hữu gốc) để Page Setup dẫn được.
5. Mục con trong menu thư viện hàm và menu chuột phải dẫn được bằng cơ chế mục menu sẵn có (`menu_item` +
   `parent` + `uia_names`); menu chuột phải là loại `context_menu` trong danh mục. Danh mục bổ sung bằng chế độ
   ghi nhận, không gõ tay (bước 6.4).

## Giới hạn, chưa thử

- **Chỉ thử Excel giao diện tiếng Anh** (máy chỉ có gói `en-us`). Với giao diện tiếng Việt, lớp cửa sổ và cấu trúc
  cây nhiều khả năng giữ nguyên nhưng **tiêu đề, tên tab, tên điều khiển là tiếng Việt**: `uia_names` của danh mục
  mới chỉ có tên tiếng Anh đã kiểm; thêm tên tiếng Việt khi chạy lại `check_catalog.py` trên máy có gói tiếng Việt
  (T9.3).
- Mới mở mỗi hộp thoại bằng một nút; Format Cells mở từ menu chuột phải (`CellMenu_FormatCells`) đã có mục menu
  ở 6.4; `Ctrl+1`, nút mở rộng nhóm Font/Alignment (mở thẳng tab tương ứng) chưa thử.
- Menu chuột phải mới ghi nhận cho ô; menu của dòng, cột, thẻ trang tính ghi nhận cùng cách khi cần.
- Hàm thống kê (AVERAGE, COUNT…) nằm ở More Functions → Statistical, chưa ghi nhận.
- Chưa thử hộp thoại con (More Colors, Custom Header, Sort Options) và các ô chọn đang mở (danh sách thả xuống của
  `Horizontal:`, `Sort by`).
- Excel đặt ngoài màn hình nên chưa kiểm khung trên màn hình thật ở các mức DPI; Desktop đã có cách vẽ khung theo
  UIA từ T2.5, kiểm ở 6.2 với `EXCEL_TESTS=1`.
