# Spike S1 — Đọc công thức lúc đang gõ và hộp thoại hàm qua UI Automation (GĐ5 bước 5.1)

**Mục tiêu:** trả lời câu hỏi của [kế hoạch xây dựng lại trình soạn](../../docs/quan-ly/ke-hoach-xay-dung-lai-soan-thu-cong.md) bước 5.1:
Desktop có đọc được nội dung thanh công thức khi học viên **đang gõ** (chưa Enter) không, nhanh tới đâu; có nhận
diện được hộp thoại Insert Function, Function Arguments và các ô tham số không. Từ đó quyết định có làm phản hồi
lúc đang gõ ở bước 5.7 hay chỉ chấm sau Enter.

**Chạy** (mỗi script mở một phiên Excel riêng bằng `DispatchEx`, đặt **ngoài màn hình**, gửi ký tự bằng
`PostMessage` vào cửa sổ lưới ô của chính phiên đó, nên không chiếm bàn phím, chuột của máy; xong thì đóng và
dừng đúng tiến trình đó):

```powershell
.venv\Scripts\python spikes\t6-9-cong-thuc-uia\spike_formula_bar.py       # dò chỗ đọc được, ~20 giây
.venv\Scripts\python spikes\t6-9-cong-thuc-uia\spike_function_dialogs.py  # độ trễ + hộp thoại hàm, ~30 giây
.venv\Scripts\python spikes\t6-9-cong-thuc-uia\spike_separator.py         # dấu phân cách tham số, ~15 giây
```

Kết quả thô: `ket-qua-thanh-cong-thuc.json`, `ket-qua-hop-thoai-ham.json`.

## Kết quả (01/12/2026, Excel 16.0 build 20326, giao diện tiếng Anh 1033, Windows dùng dấu phân cách danh sách `;`, dấu thập phân `,`)

### 1. Đọc công thức đang gõ — **đọc được**

| Cách đọc | Kết quả lúc đang gõ `=SUM(A1:A3,B` | Thời gian đọc |
|---|---|---|
| UIA `AutomationId="FormulaBar"` (lớp `XLFormulaBarEditor`, EditControl), **TextPattern** | `=SUM(A1:A3,B` | 14–60 ms |
| UIA `AutomationId="CellEdit"` ("Edit Cell", ô đang sửa trong lưới), TextPattern | `=SUM(A1:A3,B` | ~3 ms |
| Win32 `GetWindowText` của `EXCEL6` (thanh công thức), `EXCEL<` (ô sửa) | rỗng | — |
| UIA ValuePattern / LegacyIAccessible của các ô trên | rỗng | — |

- **Phải tìm thẳng theo AutomationId**: `window.Control(searchDepth=4, AutomationId="FormulaBar")` mất 150–185 ms;
  quét cả cây UIA để dò mất 5,5 s. Tìm một lần khi vào bước rồi giữ lại điều khiển.
- **Độ trễ khi gõ** (`=VLOOKUP(A1,$A$1:$B$3,2,FALSE)`, gõ từng ký tự, đọc lặp tới khi thấy ký tự mới): **không sót
  ký tự nào** trong 31 ký tự; trung vị 16–61 ms (ba lần chạy); ký tự đầu (`=`, Excel chuyển sang chế độ sửa ô)
  mất ~1 s. Hỏi mỗi 100–200 ms là đủ để phản hồi "gần như ngay".
- TextPattern không cho biết vị trí con trỏ (`GetSelection()` trả chuỗi rỗng): muốn biết đang ở tham số nào thì
  phân tích chuỗi đã gõ (tham số cuối cùng chưa đóng ngoặc).
- Trong lúc đang sửa ô, các lời gọi COM nhỏ (`Application.Ready`, đọc `Range.Value`) vẫn trả về ngay ở lần thử
  này. Khi Excel đang hiện hộp thoại (lỗi công thức, Insert Function) thì COM bị chặn tới khi hộp thoại đóng.

### 2. Hộp thoại hàm — **nhận diện được**

- Mở bằng nút **Insert Function** của thẻ Formulas (`AutomationId="FunctionWizard"`, tên "Insert Function...",
  tìm ~650 ms sau khi chọn thẻ). Nút **fx** cạnh thanh công thức **không có tên** trong cây UIA, không tìm được.
- **Insert Function** và **Function Arguments** đều là cửa sổ lớp **`bosa_sdm_XL9`** (cùng lớp với Format Cells),
  tiêu đề đúng tên hộp thoại. Điều khiển không có AutomationId, nhưng có tên rõ:
  - Insert Function: EditControl "Search for a function:", ComboBox "Or select a category:", ListControl
    "Select a function:", chữ cú pháp "SUM(number1;number2;...)" và mô tả hàm, nút OK, Cancel.
  - Function Arguments: mỗi tham số là **EditControl tên theo tham số** (`Number1`, `Number2`…) đọc được giá trị
    (`A1:B1`, Excel tự đề xuất); chữ mô tả tham số, "Formula result =", nút OK, Cancel. Lúc hộp thoại mở, thanh
    công thức hiện công thức đang dựng (`=SUM(A1:B1)`), đọc được như mục 1.
- Bấm nút trong hộp thoại bằng UIA InvokePattern được, nhưng `Invoke` **chặn tới khi hộp thoại modal đóng**: gọi
  trong luồng phụ có khởi tạo UIA riêng (`UIAutomationInitializerInThread`).

### 3. Dấu phân cách tham số — **theo cài đặt vùng của Windows**

| Gõ vào ô (máy dùng `;`) | Kết quả |
|---|---|
| `=SUM(A1:A3;B1)` | Nhận; `Formula` (tiếng Anh) = `=SUM(A1:A3,B1)` |
| `=SUM(A1:A3,B1)` | Excel bật hộp thoại **"There's a problem with this formula"**, ô vẫn đang sửa; COM bị chặn tới khi đóng hộp thoại |

Máy giảng viên, học viên ở Việt Nam thường đặt vùng Việt Nam (dấu thập phân `,` nên dấu phân cách tham số là `;`).

## Kết luận

1. **Làm phản hồi lúc đang gõ ở bước 5.7: có**, với giới hạn dưới đây. Desktop tìm `FormulaBar` (dự phòng
   `CellEdit`) theo AutomationId khi bước có `enter_formula`, hỏi TextPattern mỗi ~150 ms; chỉ báo sớm lỗi chắc
   chắn (sai tên hàm sau khi gõ `(`, tham số đã đóng sai vùng), còn lại vẫn chấm sau Enter qua `SheetChange` như
   hiện nay. Không đọc được thì lặng lẽ chuyển sang chỉ chấm sau Enter.
2. **Chuỗi đọc được là cú pháp theo máy** (`;` hoặc `,`, tên hàm tiếng Anh vì giao diện tiếng Anh): bộ tách hàm và
   tham số của bước 5.2 phải nhận dấu phân cách theo `Application.International(xlListSeparator)`; kịch bản và
   điều kiện vẫn lưu cú pháp tiếng Anh (`Formula`).
3. **Lời dẫn và gợi ý cấp 4 phải hiện công thức theo dấu phân cách của máy học viên** (Desktop đổi `,` → `;` khi
   hiện), nếu không học viên gõ theo sẽ gặp lỗi công thức. Ghi vào bước 5.6–5.7.
4. Hộp thoại Function Arguments nhận diện được theo lớp `bosa_sdm_XL9` + tiêu đề, ô tham số theo tên; dùng cho dẫn
   "chọn vùng cho tham số Number1" ở 5.7 và cho danh mục hộp thoại ở GĐ6 (spike S2).

## Giới hạn, chưa thử

- **Chỉ thử Excel giao diện tiếng Anh.** Với Office giao diện tiếng Việt: AutomationId (`FormulaBar`, `CellEdit`,
  `FunctionWizard`) nhiều khả năng giữ nguyên, nhưng **tiêu đề hộp thoại và tên điều khiển là tiếng Việt** (tên
  tham số theo tiếng Việt), cần chạy lại các script trên một máy có gói ngôn ngữ tiếng Việt trước khi dùng tên.
- Gõ bằng `PostMessage(WM_CHAR)` vào cửa sổ `EXCEL7`, không thử IME tiếng Việt (Unikey, Telex) — công thức
  thường không có dấu, nhưng chuỗi trong công thức (`"Đạt"`) có thể đi qua IME và đổi nhịp cập nhật.
- Chưa thử hàm có giao diện gợi ý (IntelliSense chọn hàm bằng Tab), mảng động, công thức dài nhiều dòng trong
  thanh công thức mở rộng.
