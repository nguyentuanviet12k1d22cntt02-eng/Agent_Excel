# Lược đồ kịch bản hướng dẫn JSON v1

**Task:** T3.2 · **Báo cáo:** mục 3.5 · **Trạng thái:** v1, chờ GVHD rà soát (T3.8)
**File:** [`schemas/tutor-script/v1/tutor-script.schema.json`](../../schemas/tutor-script/v1/tutor-script.schema.json) (JSON Schema draft 2020-12)
**Ví dụ:** [b09](../../schemas/tutor-script/v1/examples/b09-du-lieu-dang-so.json), [b22](../../schemas/tutor-script/v1/examples/b22-ham-tinh-tong.json), chuyển từ 2 kịch bản viết tay · **Test:** `packages/excel_core/tests/test_script_schema.py`

## 1. Vai trò

Kịch bản là **hợp đồng** giữa 3 phần:

| Bên | Làm gì với kịch bản |
|---|---|
| Backend | AI sinh ra → kiểm theo lược đồ → tự kiểm trên file đề/đáp án → lưu phiên bản |
| Web quản trị | Giảng viên xem, sửa, duyệt, phát hành |
| Desktop | Tải bản đã phát hành, chạy từng bước: kiểm chứng, bắt tín hiệu, hiện gợi ý |

Vì Desktop **không gọi AI**, mọi thứ Desktop cần để hướng dẫn phải có sẵn trong kịch bản: điều kiện kiểm chứng, vùng mục tiêu, gợi ý 4 cấp, phản hồi cho lỗi hay gặp.

## 2. Cấu trúc

```
kịch bản
├─ schema_version: "1"
├─ exercise        mã bài (= tutor_exercise_id trong file đề), tên, sheet làm bài, nhóm kỹ năng
├─ revision        số phiên bản kịch bản (Backend tăng)
├─ meta            nguồn gốc: ai / teacher / ai_edited, mô hình, thời điểm sinh
├─ references[]    trích dẫn: giáo trình (RAG), hướng dẫn trong file bài, ghi chú giảng viên
├─ global_checks[] điều kiện toàn bài (bảo vệ dữ liệu) → tín hiệu destructive_change
├─ steps[]         1–60 bước
│  ├─ id, title
│  ├─ task         THẺ YÊU CẦU: phải đạt gì, không nói cách làm (luôn hiện)
│  ├─ task_anchor  (tùy chọn) ô/vùng mà gia sư đứng cạnh khi hiện Thẻ yêu cầu
│  ├─ notices[]    (tùy chọn, tối đa 5) thông báo thường; có anchor thì hiện cạnh ô/vùng đó trên Excel
│  ├─ targets      cells[] (vùng target / source; trống khi bước chỉ dùng nút lệnh, ví dụ in) + sheet + ui[] (nút Ribbon theo idMso)
│  ├─ checks[]     điều kiện kiểm chứng; bước đạt khi mọi điều kiện đạt
│  ├─ checkpoints[] (tùy chọn, tối đa 8) Red Flag: cổng kiểm soát luồng đặt trong guide
│  ├─ signals      tham số tín hiệu riêng: idle_seconds, immediate_codes, max_auto_level
│  ├─ operation    (tùy chọn) thao tác cấu trúc khi đề yêu cầu làm theo quy trình, mục 2.5
│  ├─ guide[]      (tùy chọn) chuỗi thao tác dẫn từng chỗ trên Excel, mục 2.6
│  ├─ feedback[]   phản hồi riêng theo mã lỗi (error / info)
│  ├─ hints[4]     đúng 4 cấp, đúng thứ tự
│  └─ reference_ids[]
├─ sheet_groups[]  (tùy chọn) mỗi nhóm có sheet và danh sách step_ids theo thứ tự thực hiện
└─ completion      lời kết + đối chiếu tiêu chí của giảng viên với các bước
```

`sheet_groups` mô tả các đoạn liên tiếp trong `steps`. Một trang tính có thể có nhiều nhóm (làm dở, sang trang
khác rồi quay lại) và mỗi bước thuộc đúng một nhóm. Trang tính của nhóm khớp với vùng `target` đầu tiên của bước, hoặc vùng `source` đầu tiên
khi bước chỉ yêu cầu quan sát. Trường `sheet` bỏ trống ở vùng vẫn lấy từ `exercise.sheet`.
Trình sửa dùng nhóm để đánh số bước và chọn trang tính xem trước. Bản v1 chưa có `sheet_groups` được
hiển thị theo các đoạn liên tiếp có cùng trang tính. Thứ tự thực hiện và chấm vẫn lấy từ `steps`.

**Red Flag (`checkpoints[]`)** là các cổng kiểm soát luồng, không phải lời hướng dẫn. Mỗi cờ có `after`
(số thao tác của `guide` đứng trước cờ) và `checks` (id các điều kiện trong `checks` của bước, không dùng
`observation_only` vì không kiểm chứng được); các cờ xếp theo `after` tăng dần. Desktop chấm mỗi lần đọc bài:

- **Bằng chứng:** cờ chỉ được tính sau khi học viên đã thao tác trong bước — bài làm khác lần đọc đầu của
  bước (kể cả chỉ đổi định dạng) hoặc đã sửa ô. File đề đạt sẵn tiêu chí không phải bằng chứng.
- **Cờ đạt** (mọi điều kiện được trỏ tới chấm được và đạt): không dẫn lại các thao tác trước cờ, chuỗi dẫn
  bắt đầu từ thao tác `after`. Cờ đạt xa nhất được dùng.
- **Mọi cờ cuối luồng đạt** (`after` = số thao tác của `guide`), không vi phạm điều kiện toàn bài → hoàn
  thành bước ngay (kể cả khi chọn vùng hay Đã xong chưa xong), hiện `pass_message`, dừng hướng dẫn và gợi ý.
  Một cờ đạt không vượt qua được cờ cuối khác chưa đạt.
- **Cờ cuối luồng chỉ được chấm khi học viên đã tới đoạn cuối** (mọi cờ giữa đã đạt). Đang làm đoạn trước
  thì cờ cuối không báo sai (bài 07: gộp xong B16:B17 thì dẫn tiếp C16:C17, không báo C16:C17 chưa gộp).
- **Cờ cuối luồng không đạt** *sau khi học viên đã thao tác ở đoạn cuối* (bài làm khác lúc vừa tới đoạn đó;
  không có cờ giữa thì tính từ đầu bước) → bỏ chuỗi `guide`, khoanh đỏ các ô sai (tối đa 12 ô), gia sư nói
  `fail_message` (hoặc phản hồi theo mã lỗi). Cờ giữa chưa đạt thì gia sư dẫn tiếp như bình thường.
- **Chưa kiểm chứng:** điều kiện chưa chấm được, thiếu điều kiện hoặc đang vi phạm toàn bài → không bao giờ
  tính là đạt.

Trình sửa Web đặt cờ giữa các khối trên Sơ đồ nội dung. Khi bước có cờ, có khối Chọn trang tính (hoặc đã có
`guide` chỉ gồm `select_sheet` / `select_cells` / `click`), khối Chọn trang tính → `select_sheet`, khối Vùng
mục tiêu → `select_cells`, khối Chức năng → `click` theo đúng thứ tự trên sơ đồ để sinh lại `guide`; `guide` có
chọn cột/dòng hay quan sát được giữ nguyên. Điều kiện do cờ thứ n sinh ra có id `<id bước>_cp<n>_<k>` (tiêu
chí thứ k của cờ); bỏ cờ thì các điều kiện đó cũng được gỡ.

Web và excel_core (Backend, Desktop) kiểm tầng 2 bằng cùng một bộ luật. Bộ ca dùng chung
`schemas/tutor-script/v1/conformance/cross-reference.json` được chạy ở cả `test_cross_reference.py` và
`editorLogic.test.ts`: thêm hay sửa luật ở một bên thì thêm ca vào đây để bên kia cũng phải theo. Báo cáo tự kiểm
(tầng 3) lưu kèm mỗi bản được hiện trên trang soạn; câu lỗi giữ mẫu `bước <id>, điều kiện <n> (<loại>): …` và
`bước <id>: cờ Red Flag <n> …` để Web khoanh đúng khối.

Thứ tự thao tác trong `guide` (tầng 2, Web và excel_core cùng luật): Desktop dẫn từng đoạn của chuỗi, mỗi đoạn
bắt đầu ở đầu chuỗi hoặc ngay sau một cờ (`after`). Trong một đoạn, `select_sheet` và chọn vùng (`select`,
`select_cells`) chỉ được đứng đầu đoạn (mở trang tính rồi chọn vùng trên trang đó); riêng `select_cells` cuối
chuỗi sau một `click` là "quay lại vùng nhập" và cần điều kiện `number_format`. `select_sheet {sheet, text}`:
Desktop khoanh tab trang tính ở đáy cửa sổ Excel tới khi học viên mở đúng trang, rồi dẫn tiếp; không có
`select_sheet` mà học viên đang ở trang khác thì Desktop vẫn khoanh tab trang tính cần mở.

`add_sheet {sheet, text}`: học viên thêm trang tính mới tên `sheet` (bài THVP02 Bài 14 bắt đầu bằng 4 trang
"Bài làm - …"). Desktop khoanh nút + cạnh các tab (UIA: nút bên phải nhất của thanh tab, tên nút đổi theo ngôn
ngữ Office); có trang vừa thêm thì khoanh tab đó, nhắc nhấp đúp rồi gõ tên. Trang vừa thêm là trang không có lúc
bắt đầu dẫn, hoặc mang tên mặc định của Excel (Sheet1, Trang tính1) nếu học viên bấm + trước khi gia sư dẫn. Xong
khi đã có trang tên `sheet` (không phân biệt hoa thường) thì sang `add_sheet` kế tiếp. Chuỗi có `add_sheet` thì
Desktop không chỉ về trang của bước khi học viên đang đứng ở trang mới. Tầng 2: mỗi `add_sheet` cần một điều
kiện `sheet_exists` của bước có `name_pattern` khớp tên trang đó, nếu không gia sư dẫn thêm trang mà không bao
giờ xác nhận được bước.

`enter_formula {range, formula, stepwise?, text}`: học viên gõ công thức vào ô `range`. Với `stepwise` (mặc
định true, T7.7), Desktop tách mẫu công thức thành các bước nhỏ:

- chọn ô;
- gõ `=SUM(`;
- bôi đen vùng (ô tham chiếu thì bấm vào ô; cần `$` thì nhắc bấm F4);
- gõ dấu phân cách theo máy học viên;
- gõ giá trị hay điều kiện;
- mở và đóng hàm con;
- đóng ngoặc;
- Enter, hoặc Ctrl+Enter khi `range` là vùng nhiều ô.

Desktop đọc thanh công thức qua UIA để biết học viên đang ở bước nhỏ nào, rồi khoanh đúng chỗ của bước đó (vùng
cần bôi đen hoặc ô nhận công thức). Cửa sổ gia sư liệt kê các bước nhỏ dưới thao tác. Lúc học viên đang gõ,
Excel từ chối lệnh COM, nên vị trí các ô và vùng được đọc trước, lúc Excel rảnh. `stepwise: false` thì chỉ khoanh
ô và hiện cả câu `text`.

`notes` (tùy chọn) ghi ý nghĩa của từng tham số trong bảng, theo tham số như viết trong `formula`, ví dụ
`{"C4": "chức vụ cần tra", "$H$4:$I$6": "bảng phụ cấp"}`. Desktop ghép lời này vào bước nhỏ gõ tham số đó:
"Bấm vào ô C4 — chức vụ cần tra". Khi so khớp, Desktop bỏ qua dấu `$` và không phân biệt hoa thường. Lời
này do phần gợi ý điền sẵn (tên cột theo tiêu đề), rồi AI soạn lại hoặc giảng viên sửa.

`dialog {dialog, tab?, control?, text}` (GĐ6): thao tác trong hộp thoại Excel đang mở. `dialog`, `tab`, `control`
là mã trong danh mục [`excel_core/data/dialogs.json`](../../packages/excel_core/src/excel_core/data/dialogs.json)
(ví dụ `FormatCells` / `number` / `category_currency`); bỏ `tab` thì lấy tab của điều khiển trong danh mục, bỏ
`control` thì chỉ cần mở tab. Tầng 2 báo mã không có trong danh mục hoặc điều khiển nằm ở tab khác. Desktop:
hộp thoại chưa mở (hoặc đã đóng) thì chỉ về nút mở (thao tác `click` đứng trước, không có thì nút đầu trong
`openers` của danh mục); đang mở thì khoanh tab cần mở, mục phải chọn trước (`after`) hoặc chính điều khiển, rồi
sang thao tác kế khi đã xong: mục, nút chọn, tab đã được chọn; ô đánh dấu đã đánh dấu; ô nhập, ô chọn, nút đã
được bấm vào. Tìm không thấy điều khiển (bản Excel, ngôn ngữ giao diện khác danh mục) thì không khoanh, lời dẫn
vẫn hiện. `select_cells` cuối chuỗi sau `click` hoặc `dialog` là "quay lại vùng nhập". Ví dụ:
`examples/b09-dinh-dang-hop-thoai.json` (Format Cells → Number → Currency).

Vị trí thông báo (`task_anchor`, `notices[].anchor`) gồm `range` và `sheet` tùy chọn, phải nằm trên trang
tính có trong `targets.cells` của bước. Desktop vẽ khung nét đứt màu tím ở vị trí đó: Thẻ yêu cầu không có
nhãn và gia sư đứng cạnh khung; thông báo thường có nhãn là câu thông báo rút gọn, câu đầy đủ hiện trong
cửa sổ gia sư. Khi đang dẫn từng thao tác (`guide`), khung thao tác được ưu tiên.

Bước tương tác có thể dùng `guide` với `select_cells` để đợi học viên chọn đúng vùng ô, rồi dùng `observe`
với `control: "NameBox"` để chỉ Hộp Tên trên thanh công thức. Điều kiện `learner_answer` cung cấp câu hỏi,
đáp án và phản hồi cho khung trả lời Desktop. Học viên đọc phản hồi đúng trước khi bấm tiếp tục.

Để bắt buộc chọn vùng trước khi hoàn thành bước, thêm điều kiện vào `checks`:
`{"type": "range_selected", "sheet": "Thực hành", "range": "E7:E10"}`. Điều kiện này khác với
`guide.select_cells`: `guide` chỉ dẫn vị trí, còn `range_selected` tham gia quyết định hoàn thành bước.
Desktop ghi nhận vùng đã chọn đúng trong bước hiện tại; mọi điều kiện khác vẫn phải đạt. Tín hiệu từ
bước cũ được loại bỏ khi chuyển bước, quay lại hoặc làm lại. Backend chỉ tự kiểm được cấu trúc của điều
kiện và cảnh báo cần chạy thử trên Desktop.

### 2.1. Gợi ý 4 cấp

Lược đồ dùng `prefixItems` để bắt buộc **đúng 4 phần tử, đúng thứ tự cấp**, mỗi cấp có hình dạng riêng:

| Cấp | Tên | Bắt buộc có | Hiện ở đâu |
|---|---|---|---|
| 1 | Định hướng | `text` | Cửa sổ gia sư |
| 2 | Gợi ý công cụ | `text` | Cửa sổ gia sư |
| 3 | Chỉ vị trí | `text` + `highlight[]` (vùng ô và/hoặc nút, **theo thứ tự**) | Cửa sổ gia sư + **overlay** trên Excel |
| 4 | Hướng dẫn chi tiết | `text` + `actions[]` (≤ 10 thao tác), `alternative` tùy chọn | Cửa sổ gia sư |

`guide[]` trong gợi ý cấp 4 theo mục 2.6 được dùng chung từ cấp 3. Gia sư khoanh vị trí của thao tác đang
thực hiện. Khi có `select_cells`, gia sư chỉ nút sau khi vùng chọn khớp đúng phạm vi. Bỏ chọn hoặc chọn sai
vùng sẽ đưa khung về thao tác chọn. Gợi ý cấp 4 chỉ có `actions[]` hiện từng dòng với nút xem thao tác trước
và tiếp theo.

Khi nào hiện cấp nào: [luat-goi-y.md](luat-goi-y.md).

### 2.2. Vùng mục tiêu

- **Ô:** địa chỉ A1 **một vùng liền kề**, không tên sheet (`sheet` là trường riêng, mặc định `exercise.sheet`). Không cho địa chỉ ghép `A1:A5,C1:C5`, vì Excel lỗi trên máy định dạng Việt Nam (quy tắc code 2.3 mục 7). `role`: `target` (nơi phải làm) hoặc `source` (dữ liệu nguồn, chỉ đọc).
- **Giao diện:** `{"tab": "TabHome", "control": "CommaStyle"}`, là **AutomationId = idMso**, không phụ thuộc ngôn ngữ Office (T2.4). Danh mục: [danh-muc-idmso.md](../../spikes/t2-4-uia-ribbon/danh-muc-idmso.md). Lược đồ chặn tên có dấu cách (`"Comma Style"`) để tránh lưu nhầm tên hiển thị.

### 2.3. Điều kiện kiểm chứng

25 loại theo [danh-muc-dieu-kien.md](danh-muc-dieu-kien.md), mỗi loại có `$defs/check_<type>` riêng với tham số chặt (`additionalProperties: false`). Các quyết định chính:

| Quyết định | Lý do |
|---|---|
| Giá trị kỳ vọng mặc định `{"from": "solution"}`, hoặc `{"from": "range"}` | Không ghi cứng số liệu trong kịch bản (T2.6: AI bịa số) |
| `number_format` so theo ý nghĩa: `categories`, `decimals`, `thousands_separator` | Mã định dạng khác nhau giữa máy vi-VN và en-US (T1.2) |
| `alignment.horizontal` so theo **căn lề hiển thị**: ô General chứa số tính là `right` (chỉnh ở T4.4; trước đó ghi `["general","right"]` làm bước căn phải đạt sẵn trên đề, tầng 3 bắt được) | Excel tự căn phải số (T2.6) |
| `formula_consistent` ghi chú "luôn kèm `value_equals`" | R1C1 không bắt được lỗi `$` (đã kiểm chứng) |
| `sorted_by`, `autofilter`: cột theo **tiêu đề**, không theo chữ cái | Quy tắc code 2.3 mục 9 |
| `global_checks` chỉ nhận `data_unchanged`, `is_formula` | Điều kiện toàn bài chỉ để bảo vệ dữ liệu |
| Thêm `chart` (biểu đồ) | Phạm vi đề cương có biểu đồ; bài trung cấp sẽ dùng |
| `printed_to_pdf` | Chấm được nhờ sự kiện `WorkbookBeforePrint` (T2.4); khoảng trang, số bản đọc trên trang in |
| `targets.sheet` khi `cells` trống | Bước không có vùng ô vẫn phải biết thuộc trang tính nào |

### 2.4. Phản hồi riêng và tín hiệu

- `feedback[].code` là mã lỗi điều kiện trả về (`stored_as_text`, `absolute_reference`…). Desktop chọn câu phản hồi theo mã lỗi thay vì chỉ báo "sai". `severity: info` dùng cho trường hợp **chấp nhận nhưng nhắc nhẹ**.
- `signals.immediate_codes`: mã lỗi phải phản hồi **ngay**, không chờ (b09 bước 4: gõ đè lên công thức).
- `signals.max_auto_level`: cấp cao nhất gia sư tự đưa ra; cấp cao hơn chỉ khi học viên bấm trợ giúp (không làm thay).

### 2.5. Bước theo quy trình trong đề (`operation`, T5.9)

Có đề yêu cầu làm lần lượt các thao tác cấu trúc mà nhiều bước triệt tiêu nhau. Bài 06 ghi trong khối chữ của
hình vẽ: hiện cột E → chèn cột sau G → ẩn H → chỉnh độ rộng I, J → hiện H → xóa D, E, H. So file đề với file
đáp án chỉ còn "xóa 2 cột, đổi độ rộng". Bước ứng với một thao tác như vậy ghi thêm:

```json
"operation": { "action": "delete", "axis": "cols", "lines": ["D", "E", "H"] }
```

| Trường | Ý nghĩa |
|---|---|
| `action` | `hide`, `unhide`, `insert` (chèn **trước** `lines[0]`, `count` dòng/cột), `delete`, `resize` (`sizes` theo từng dòng/cột) |
| `axis`, `lines` | `cols` + chữ cột hoặc `rows` + số dòng, **theo bố cục lúc làm bước** (như đề ghi) |

Điều kiện của bước này ghi theo **trạng thái ngay sau thao tác**: `row_col_hidden`, `row_col_size`; chèn/xóa
thì kiểm vài ô tiêu đề nằm đúng chỗ bằng `value_equals` giá trị ghi sẵn (kể cả cột ngay trước chỗ chèn, để
bắt chèn nhầm chỗ). Tầng 3 và chấm thử dựng trạng thái mong đợi sau từng bước bằng cách làm lần lượt các thao
tác trên file đề (`excel_core.procedure`; đã đối chiếu Excel thật trên bài 06: giá trị, ô gộp, cột ẩn, độ rộng
khớp từng bước). Desktop không cần trường này: gia sư đi theo thứ tự bước, chấm trên Excel đang mở.

### 2.6. Dẫn từng thao tác (`guide`)

Chuỗi thao tác của bước, gia sư khoanh **một chỗ mỗi lúc**: chọn đúng cột/dòng (`select`, khoanh dải tiêu đề
cột, nhãn nằm phía trên) → bấm nút Ribbon (`click` + `tab`) → chọn mục trong menu thả xuống (`click` với mã mục
theo idMso: `HideUnhideMenu`, `ColumnsUnhide`, `ColumnWidth`, `SheetColumnsInsert`, `SheetColumnsDelete`…;
Desktop tra tên hiển thị trong `MENU_ITEMS` của `monitor/excel_link.py`). Chỗ đang dẫn tính lại liên tục từ vùng
đang chọn và menu đang mở, nên tự quay lui: bỏ chọn hay chọn sai cột thì về bước chọn, đóng menu thì về nút
mở menu. Backend sinh `guide` cho mọi bước quy trình (T5.9); bước khác chưa có thì khoanh như cũ.

Bước có `operation`, Desktop còn so bài làm với trạng thái mong đợi trước/sau bước (bố cục, dòng/cột ẩn): khác
cả hai là bấm nhầm lệnh, gia sư nêu chỗ sai và nhắc Ctrl+Z; bài làm quay về trạng thái lúc bắt đầu một bước
trước (đã hoàn tác) thì phiên lùi về bước đó.

## 3. Kiểm tra kịch bản: 3 tầng

| Tầng | Kiểm gì | Ở đâu | Có từ |
|---|---|---|---|
| 1. Lược đồ | Cấu trúc, kiểu, tham số, đúng 4 cấp gợi ý | `excel_core.script.schema_issues()` (`jsonschema`) | T3.2 |
| 2. Tham chiếu chéo | id bước, id điều kiện không trùng; `reference_ids`, `completion.step_ids` trỏ tới cái có thật; `feedback.code` và `signals.immediate_codes` là mã mà điều kiện của bước (hoặc điều kiện toàn bài) **trả về được**; một mã chỉ một phản hồi; vùng/nút `highlight` nằm trong `targets` của bước; vị trí thông báo nằm trên trang tính của bước; Red Flag trỏ tới điều kiện có thật, không phải `observation_only`, `after` tăng dần và không vượt số thao tác của `guide`; `expected.range` cùng kích thước vùng kiểm | `excel_core.script.cross_reference_issues()` | T4.5 |
| 3. Tự kiểm trên file | Mọi điều kiện **đạt trên đáp án**; mọi bước **chưa đạt trên đề** (điều kiện riêng lẻ đạt sẵn chỉ là cảnh báo: điều kiện giữ); mỗi cờ Red Flag **chưa đạt trên đề** (cờ đạt sẵn là lỗi vì không chứng minh được học viên đã làm); điều kiện toàn bài đạt trên cả hai; **độ phủ diff** theo loại thay đổi (thay đổi định dạng số phải có điều kiện `number_format` phủ...); chữ gợi ý không có địa chỉ ô và số liệu không có trong bài. Kịch bản có `operation`: so trên trạng thái ngay trước/sau từng bước; làm hết các thao tác phải ra bố cục, dòng/cột ẩn như đáp án; thao tác vô nghĩa (hiện cột đang không ẩn) là lỗi | `excel_core.script.self_check_files()`, Backend (T5.5) | T4.5, T5.9 |

Kết quả tầng 3 chia **lỗi** (phải sửa trước khi gửi duyệt) và **cảnh báo** (giảng viên xem lại). Kiểm nhanh một kịch bản:

```powershell
.venv\Scripts\python -m excel_core.script kich-ban.json --starter de.xlsx --solution dap-an.xlsx
```

Hai kịch bản mẫu chạy qua cả 3 tầng trên file test cùng bố cục ([tests/fixtures](../../packages/excel_core/tests/fixtures/README.md)), độ phủ diff 100%. Tầng 3 đã bắt được lỗi thật của bản b09 đầu tiên: bước "căn phải" đạt sẵn trên file đề (lỗi T2.6), sửa bằng cách so căn lề hiển thị (mục 2.3).

Tầng 1 và 2 chạy ở **cả Backend (trước khi lưu) và Desktop (sau khi tải)**: Desktop không chạy kịch bản hỏng.

## 4. Phiên bản và phát hành

### 4.1. Phiên bản lược đồ (`schema_version`)

- Thêm trường **tùy chọn** hoặc loại điều kiện mới → vẫn là v1 (kịch bản cũ vẫn hợp lệ). Desktop cũ gặp loại điều kiện lạ thì **bỏ qua bước đó và báo** thay vì crash.
- Đổi tên, xóa, đổi nghĩa trường → **v2** ở thư mục mới `schemas/tutor-script/v2/`, không sửa đè (quy tắc code mục 4.1). Backend lưu kèm `schema_version` để biết đọc bằng lược đồ nào.

### 4.2. Phiên bản kịch bản (`revision`) và trạng thái

```mermaid
stateDiagram-v2
    [*] --> draft: AI sinh / giảng viên tạo
    draft --> draft: giảng viên sửa (lưu revision mới)
    draft --> pending_review: gửi duyệt (tầng 1–2; tầng 3 hoặc miễn trừ; chạy thử trên Excel)
    pending_review --> draft: từ chối (kèm góp ý)
    pending_review --> approved: duyệt
    approved --> published: phát hành
    published --> archived: phát hành bản mới hơn
    archived --> [*]
```

- **Mỗi lần lưu là một `revision` mới, không sửa đè.** Giữ được lịch sử "AI sinh gì, giảng viên sửa gì", là dữ liệu cho đánh giá chất lượng kịch bản AI so với giảng viên (đề cương 5.2: tỉ lệ bước phải chỉnh sửa).
- **Điều kiện gửi duyệt** (GĐ8 bước 8.4, `services/submission_service.py`): qua tầng 1–2; tầng 3 trên file đề và đáp án đạt, hoặc mỗi chỗ chưa đạt (điều kiện không đạt, điều kiện không chấm được trên file mà chưa đạt khi chạy thử, lỗi tầng 3 như bước đạt sẵn trên đề hay Red Flag) có **ghi chú miễn trừ**; điều kiện chỉ chấm được trên Desktop (`range_selected`, `learner_answer`, `printed_to_pdf`, `observation_only`) phải **đạt trên Excel ở một lần chạy thử đúng phiên bản đó** (`script_preview_runs`), không miễn trừ được. Ghi chú lưu ở `self_check_report.submission`; người duyệt xem đủ bằng chứng qua `GET /scripts/{id}/submission-check` trên trang phiên bản.
- **Mỗi bài tại một thời điểm có tối đa một bản `published`.** Phát hành bản mới thì bản cũ chuyển `archived`.
- **Phát hành** = Backend nhúng `tutor_exercise_id` vào file đề (openpyxl, thuộc tính tùy chỉnh, T2.3) và mở cho Desktop tải.
- Desktop lưu bản đã tải kèm `revision`; khi có mạng thì hỏi Backend bản mới nhất (ETag). Phiên học đang dở **giữ nguyên revision cũ** tới khi xong, để nhật ký không bị trộn hai phiên bản.

Thiết kế bảng: [csdl.md](csdl.md) (`script_versions`). API: [openapi.yaml](openapi.yaml).

## 5. Chuyển từ kịch bản viết tay

| Kịch bản tay | JSON |
|---|---|
| Thẻ yêu cầu | `task` |
| Vùng mục tiêu: trang tính / tham chiếu / giao diện | `targets.cells` (`target` / `source`), `targets.ui` |
| Điều kiện kiểm chứng (a), (b), (c) | `checks[]`, mỗi ý một điều kiện |
| Tín hiệu kích hoạt | phần chung do Teaching Agent tự bắt (luật gợi ý); phần riêng ghi ở `signals` |
| Phản hồi riêng cho lỗi hay gặp | `feedback[]` theo mã lỗi |
| Bảng gợi ý cấp 1–4 | `hints[]`; cấp 3 *(Overlay)* → `highlight[]`; cấp 4 đánh số → `actions[]` |
| Điều kiện toàn bài | `global_checks[]` |
| Bảng "Hoàn thành bài" | `completion.criteria` |

Khi chuyển, đã sửa 2 điểm: (1) gợi ý **không ghi địa chỉ ô và số liệu cụ thể** trong chữ (vị trí đã có overlay chỉ), theo quyết định 8 của GĐ2; (2) bỏ phản hồi "dán kèm định dạng" của b09, vì chưa có điều kiện nào trả mã lỗi đó. Ghi nhận để thêm khi làm `checks/` (T4.4).

## 6. Còn mở

1. Câu hỏi cho GVHD trong 2 kịch bản tay (Thành tiền có phải bước bắt buộc; `0.00` có được chấp nhận; `=SUM(C9,D9,E9)`). Bản JSON đang theo phương án nháp.
2. ~~Thông báo lỗi của `jsonschema` với `oneOf` khó đọc.~~ Đã làm ở T6.4: Web kiểm kịch bản bằng Ajv trên cùng file lược đồ, kiểm riêng từng điều kiện theo đúng loại (`type`) để bỏ lỗi nhiễu của `oneOf`, đổi lỗi thành câu tiếng Việt kèm vị trí (ví dụ "Bước 2 › Gợi ý cấp 4 › Thao tác 1"); xem `apps/web/src/features/script-editor/scriptSchema.ts`. Mã lỗi cho ô chọn phản hồi lấy từ câu "Mã lỗi: …" trong mô tả `$defs/check_*`.
3. ~~Danh sách mã lỗi chuẩn cho từng loại điều kiện.~~ Đã chốt ở T4.4: [danh-muc-dieu-kien.md mục 6](danh-muc-dieu-kien.md#6-mã-lỗi-đã-chốt-khi-cài-đặt-t44); mô tả `$defs/check_*` trong lược đồ khớp với code (có test).
