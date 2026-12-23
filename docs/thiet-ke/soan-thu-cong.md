# Thiết kế trình soạn kịch bản thủ công

**Trạng thái:** đã chốt các câu hỏi thiết kế (mục 9), chờ GVHD xác nhận (bước 0.4 của [kế hoạch xây dựng lại](../quan-ly/ke-hoach-xay-dung-lai-soan-thu-cong.md)). Tài liệu này là hợp đồng cho các bước từ GĐ1 trở đi; thay đổi phải sửa ở đây trước khi sửa code.

Đọc kèm: [lược đồ kịch bản v1](luoc-do-kich-ban.md), [danh mục điều kiện](danh-muc-dieu-kien.md), [luật gợi ý](luat-goi-y.md), [CSDL](csdl.md), [OpenAPI](openapi.yaml).

## 1. Hai loại tài liệu

| | Tài liệu soạn (`authoring/1`) | Kịch bản chạy (`tutor-script` v1) |
|---|---|---|
| Ai đọc, ai ghi | Web ghi và đọc; Backend kiểm và lưu | Backend sinh ra; Desktop đọc |
| Lược đồ | `schemas/authoring/v1/authoring.schema.json` (mới) | `schemas/tutor-script/v1/tutor-script.schema.json` |
| Cho phép chưa xong | Có: khối thiếu trường, bước chưa có kiểm chứng | Không: phải qua tầng 1–2 |
| Lưu ở | `script_drafts.content`, `script_versions.authoring` | `script_versions.content` |
| Sinh ra bằng | Giảng viên thao tác trên sơ đồ | `excel_core.authoring.compile()` |

```mermaid
flowchart LR
  W[Web: sơ đồ kịch bản] -- PUT tài liệu soạn --> B[Backend]
  B -- compile + tầng 1–2 --> B
  B -- issues gắn khối --> W
  B -- finalize: lưu content + authoring --> V[(script_versions)]
  V -- content --> D[Desktop]
  V -- authoring, hoặc decompile(content) với bản cũ --> W
```

Web **không** biên dịch và **không** lưu nội dung soạn trong `localStorage`. Mọi thứ thấy trên sơ đồ có trong tài liệu soạn trên máy chủ.

## 2. Lược đồ tài liệu soạn v1

### 2.1. Gốc

| Trường | Kiểu | Ghi chú |
|---|---|---|
| `format` | `"authoring/1"` | Bắt buộc |
| `exercise` | `{ title, summary?, sheet, skills[] }` | Mã bài không lưu ở đây: Backend gắn `exercise.id = exercises.code` khi biên dịch |
| `references[]` | `{ id, kind, title, location?, quote?, textbook_chunk_id? }` | `kind`: `textbook` hoặc `exercise_file` như v1 |
| `global_checks[]` | `Criterion` | Như `global_check` của v1 |
| `completion` | `{ message?, criteria[]: { text, step_ids[] } }` | Tùy chọn |
| `groups[]` | `Group` | Thứ tự nhóm là thứ tự làm bài |

`Group = { id, sheet, steps[]: Step }`. Biên dịch ra `sheet_groups` và nối `steps` theo đúng thứ tự nhóm. Một trang tính có thể có
nhiều nhóm: làm dở, sang trang khác rồi quay lại.

### 2.2. Bước

| Trường | Kiểu | Ghi chú |
|---|---|---|
| `id` | id v1 (`^[a-z][a-z0-9_]*$`, ≤ 40) | Ổn định suốt đời bước, dùng trong `completion` và nhật ký |
| `title` | chuỗi | |
| `skills[]`, `reference_ids[]` | | Ghi đè theo bước |
| `blocks[]` | `Block` | Thứ tự đúng như trên sơ đồ |
| `hints` | `{ "1"…"4": { text, reference_ids[], auto } }` | `auto = true`: cấp 3 (vùng khoanh) và cấp 4 (các thao tác) được sinh từ khối; giảng viên sửa thì `auto = false` |
| `feedback[]` | `{ code, message, severity }` | Như v1 |
| `signals` | `{ idle_seconds?, immediate_codes[], max_auto_level? }` | Như v1 |

### 2.3. Khối

Mọi khối có `id` (`^b[a-z0-9]{6}$`, duy nhất trong **cả tài liệu**, Web sinh ngẫu nhiên) và `kind`. Các trường khác được phép thiếu trong bản đang soạn; khối thiếu trường bắt buộc thì không được biên dịch và có lỗi gắn đúng trường.

| `kind` | Trường (★ bắt buộc để biên dịch) | Giai đoạn |
|---|---|---|
| `task` | ★`text`, `anchor { sheet, range }` | GĐ1 |
| `notice` | ★`text`, `anchor` | GĐ1 |
| `sheet` | ★`sheet`, `instruction` | GĐ1 |
| `range` | ★`range`, `sheet`, `role` (`target`/`source`), `label`, `instruction`, `in_targets` (mặc định true), `in_guide` (mặc định true với vùng mục tiêu) | GĐ1 |
| `ribbon` | ★`control`, `tab`, `label`, `instruction`, `in_targets`, `in_guide` (mặc định true) | GĐ1 |
| `checkpoint` | ★`criteria[]` hoặc `uses[]` (id điều kiện của khối khác trong bước), ★`pass_message`, `fail_message` | GĐ1 |
| `verify` | `criteria[]` — kiểm chứng kết quả, bước đạt khi mọi điều kiện đạt (không phải cổng giữa luồng) | GĐ1 |
| `confirm` | ★`confirm_text`, `check_id`, `sheet`, `description` | GĐ1 |
| `question` | ★`prompt`, ★`answer`, ★`correct_message`, ★`wrong_message` | GĐ1 |
| `raw` | `guide_items[]`, `checks[]`, `operation` (nguyên văn từ v1, chỉ đọc) | GĐ1 |
| `lines` | ★`axis`, ★`lines[]`, `instruction` (thao tác `select` của v1 không ghi trang tính: chọn trên trang đang hướng dẫn) | GĐ4 |
| `ribbon` + `observe: true` | như `ribbon`; quan sát nút dùng chung bộ chọn Ribbon nên là tùy chọn của khối `ribbon`, không tách khối riêng | GĐ4 |
| `operation` | ★`action`, ★`axis`, ★`lines[]`, `count` (chèn), ★`sizes` (đổi kích thước) — mỗi bước một khối; Web xem trước qua `POST /exercises/{id}/operation-preview` (mô phỏng trên file đề, đề xuất Red Flag, lấy số đo theo đáp án) | GĐ4 |
| `formula` | ★`range`, ★`function` + `arguments[]` (`range`/`value`/`expression`/`call` hàm con lồng nhau/{} bỏ trống) hoặc ★`formula` nguyên văn, `label`, `instruction`, `in_targets`, `stepwise` (false: không dẫn từng bước nhỏ lúc gõ, T7.7), `argument_notes` (ý nghĩa tham số → guide `notes`) | GĐ5 |
| `fill` | ★`from`, ★`range`, `method` (`fill_handle`/`copy_paste`), `label`, `instruction`, `in_targets` (bản nháp ghi `source`, đổi thành `from` cho khớp thao tác `fill` của v1; bản nháp có `require` cho khối `formula`, nay mức chặt chọn bằng Red Flag: Mức 1–3 của “Lấy từ đáp án” hoặc nút “Thêm Red Flag kiểm công thức”) | GĐ5 |
| `dialog` | ★`dialog`, `tab`, `control` (cần tab hoặc điều khiển; mã theo danh mục `excel_core/data/dialogs.json`, Web đọc qua `@excel-data`), `instruction` | GĐ6 |

`Criterion` là một điều kiện v1 không có `id` (id do biên dịch sinh).

## 3. Biên dịch `authoring/1 → tutor-script v1`

Hàm thuần, tất định: `compile(doc, exercise_code) -> CompileResult(script | None, issues[])`, trong `packages/excel_core/src/excel_core/authoring/compile.py`.

### 3.1. Từng bước

Duyệt `blocks` theo thứ tự, giữ biến `guide` (danh sách thao tác) và bảng nguồn (vị trí trong kịch bản → khối):

| Khối | Ghi vào bước v1 |
|---|---|
| `task` | `task`, `task_anchor`. Thiếu khối `task` → lấy `notice` đầu tiên, nếu không có thì lỗi |
| `notice` | thêm vào `notices[]` (tối đa 5) |
| `sheet` | `guide += select_sheet`; `add: true` (Thêm trang tính mới) → `guide += add_sheet` |
| `range` mục tiêu | `targets.cells += …`, `guide += select_cells` |
| `range` nguồn | `targets.cells += …` (không vào `guide`) |
| `ribbon` / `observe` | `targets.ui += …`, `guide += click` / `observe` |
| `dialog` | `guide += dialog` (mã hộp thoại, tab, điều khiển không có trong danh mục hoặc điều khiển khác tab → `control_invalid`; lời dẫn mặc định theo tên Excel hiện: “Trong hộp thoại Format Cells, tab Number: chọn Currency.”) |
| `lines` | `guide += select` (cột chữ in hoa, dòng số; sai trục hoặc trùng → `range_invalid`) |
| `operation` | `operation` (mỗi bước tối đa một), thêm điều kiện trạng thái sau thao tác từ `excel_core.procedure` |
| `checkpoint` | `checks += criteria` (id sinh nếu thiếu), `checkpoints += { after: len(guide) lúc gặp khối, checks: criteria + uses, pass_message, fail_message }` |
| `verify` | `checks += criteria` (giữ id nếu có, không sinh) |
| `confirm`, `question` | `checks += observation_only` / `learner_answer` |
| `raw` | chép nguyên `guide_items`, `checks`, `operation` vào đúng vị trí |

Sau khi duyệt:

- `hints`: cấp 1–2 lấy chữ giảng viên viết; cấp 3 `auto` thì `highlight` = các `range` mục tiêu và `ribbon` của bước; cấp 4 `auto` thì `actions` = lời dẫn của từng thao tác trong `guide`.
- Bước không có điều kiện nào → thêm `observation_only` mặc định và **cảnh báo** `no_auto_check`.
- `guide` dài hơn 20 → lỗi, không cắt bớt.

### 3.2. Mã điều kiện

Điều kiện sinh từ khối `b1k9x2a` có id `b1k9x2a_1`, `b1k9x2a_2`… (độ dài ≤ 40, duy nhất vì id khối duy nhất). Điều kiện trong khối `raw` giữ id cũ. Như vậy sửa một khối không đổi id điều kiện của khối khác, và nhật ký Desktop đối chiếu được giữa các phiên bản.

### 3.3. Lỗi và cảnh báo

```json
{
  "level": "error",
  "code": "range_invalid",
  "path": "/groups/0/steps/2/blocks/1/range",
  "block_id": "b1k9x2a",
  "message": "Vùng ô \"F9:\" không hợp lệ."
}
```

- `level`: `error` chặn **lưu thành phiên bản**, không chặn lưu dở; `warning` không chặn gì.
- Lỗi tầng 1–2 của kịch bản v1 (`ScriptIssue.path` dạng `/steps/3/checks/1`) được dịch về khối qua bảng nguồn; không dịch được thì gắn vào bước.
- Danh sách `code` công bố trong `excel_core/authoring/issues.py`, Web chỉ dựa vào `code` và `path`, không phân tích `message`.

## 4. Chuyển ngược `tutor-script v1 → authoring/1`

`decompile(script) -> doc` dùng khi mở phiên bản cũ chưa có `authoring` và khi nhập JSON.

- Nhận ra mẫu `range`/`ribbon`/`sheet`/`checkpoint`/`confirm`/`question` như bảng 3.1 theo chiều ngược.
- Phần không nhận ra (thao tác loại chưa có khối, `operation`, điều kiện không thuộc cờ nào) gom vào khối `raw` đặt đúng vị trí trong luồng.
- Điều kiện bắt buộc: `compile(decompile(s)).script == s` (trừ thứ tự khóa) cho mọi kịch bản v1 hợp lệ. Test khứ hồi chạy trên mọi ví dụ v1 và dữ liệu thử.

## 5. Lưu trữ

### 5.1. Bảng `script_drafts` (migration `0003_authoring`)

| Cột | Kiểu | Ghi chú |
|---|---|---|
| `exercise_id`, `author_id` | UUID, khóa chính | Có sẵn. Một bản đang soạn cho mỗi bài × người soạn |
| `edit_token` | UUID | Có sẵn. Đổi mỗi lần lưu, dùng chống ghi đè |
| `format` | `varchar(20)` | Mới. `authoring/1`; hàng cũ đặt `tutor-script/1` |
| `content` | JSON | Có sẵn. Tài liệu soạn (hàng cũ: kịch bản v1) |
| `base_version_id` | UUID null, FK `script_versions` `ON DELETE SET NULL` | Mới. Phiên bản đang sửa; null là soạn mới |
| `compiled` | JSON null | Mới. Kết quả biên dịch gần nhất (null khi còn lỗi) |
| `issues` | JSON | Mới. Lỗi/cảnh báo gần nhất |
| `saved_count` | integer | Mới. Số lần lưu, để hiển thị và đo |
| `updated_at` | timestamp | Có sẵn |

**Chuyển dữ liệu:** migration chỉ thêm cột và đặt `format = 'tutor-script/1'` cho hàng cũ, không import `excel_core`. Khi đọc một hàng `tutor-script/1`, dịch vụ gọi `decompile` và trả tài liệu soạn; lần lưu kế tiếp ghi lại dưới dạng `authoring/1`.

### 5.2. Bảng `script_versions`

Thêm `authoring` (JSON null). Phiên bản tạo từ trình soạn mới luôn có; bản cũ để null và được `decompile` khi mở.

### 5.3. Bảng mới ở các giai đoạn sau

`script_preview_runs` (GĐ8 bước 8.3): xem [csdl.md](csdl.md).

`script_templates` (GĐ9 bước 9.1): mẫu là tài liệu soạn authoring/1, hai loại:

- **Mẫu bước** (`steps`): bước đang chọn trong nhóm trang tính của nó, kèm các nguồn trích dẫn bước dùng (ở bước và ở các cấp gợi ý). Áp dụng: chèn bản sao vào cuối nhóm trang tính đang chọn (chưa chọn thì nhóm của trang tính mặc định, chưa có thì mở nhóm mới); mã bước, mã khối, mã điều kiện đều mới, Red Flag trỏ tới điều kiện của chính bản sao (cùng hàm `copyStep` với Nhân bản bước); ô ở trang tính của mẫu chuyển sang trang tính của nhóm nhận; nguồn trùng mã và trùng nội dung thì dùng chung, trùng mã khác nội dung thì thêm với mã mới. Không chèn quá 60 bước.
- **Mẫu cả bài** (`script`): toàn bộ bản đang soạn trừ tên bài. Áp dụng: bản đang soạn thành bản sao của mẫu (hỏi lại nếu đã có bước, hoàn tác được), tên bài theo bài đang soạn, khối và điều kiện toàn bài ở trang tính mặc định của mẫu chuyển sang trang tính mặc định của bài.

Backend chỉ kiểm cấu trúc (lược đồ authoring) và kích thước (1 MB), không biên dịch: mẫu tách khỏi bài gốc nên trang tính, vùng ô có thể chưa khớp bài dùng; bộ biên dịch báo lỗi sau khi áp dụng như với mọi bản đang soạn. Rà trang tính, vùng lệch khi đưa kịch bản sang bài khác là bước 9.2. API: `GET/POST /script-templates`, `GET/PATCH /script-templates/{id}` ([openapi.yaml](openapi.yaml)).

## 6. API

Đều yêu cầu vai trò giảng viên hoặc quản trị. Bản đang soạn chỉ người soạn đọc và ghi được.

| Phương thức, đường dẫn | Vào | Ra | Lỗi |
|---|---|---|---|
| `GET /exercises/{id}/script-draft?as_authoring=` | | `DraftOut`, hoặc `null` khi chưa có. `as_authoring=true`: bản kiểu cũ đủ cấu trúc được chuyển ngược (chưa ghi lại) | |
| `PUT /exercises/{id}/script-draft` | `{ expected_token, content }` | `DraftOut` | 409 `script_draft_conflict`; 422 `script_draft_too_large` (> 1 MB, giữ mã của API cũ); 422 `script_draft_invalid` khi `content` sai lược đồ tài liệu soạn |
| `POST /exercises/{id}/script-draft/from-version/{version_id}` | `{ replace: bool }` | `DraftOut` | 409 `script_draft_exists` khi đang có bản khác và `replace = false` |
| `DELETE /exercises/{id}/script-draft` | | 204 | |
| `POST /exercises/{id}/script-draft/finalize` | `{ edit_token }` | `ScriptVersionSummary` | 409 `script_draft_conflict`; 422 `script_draft_invalid` kèm `issues` |
| `POST /exercises/{id}/script-draft/self-check` (GĐ8) | `{ edit_token }` | báo cáo tầng 3 gắn khối | 422 khi còn lỗi biên dịch |
| `GET /exercises/{id}/step-suggestions` (GĐ9) | | các bước authoring/1 gợi ý từ diff đề/đáp án, thay đổi bỏ qua kèm lý do | |
| `POST /exercises/{id}/authoring-transfer-preview` (GĐ9) | `{ content, sheet_map, range_map }` | tài liệu soạn đã đổi, trang tính của nguồn và của bài, `locations`, kết quả biên dịch | 422 `transfer_invalid` (không phải authoring/1, sai lược đồ); 422 `transfer_path_invalid` (vị trí trong `range_map` không phải địa chỉ) |

**Bản soạn kiểu cũ:** từ bước 1.6, PUT chỉ nhận tài liệu soạn (khác thì 422 `script_draft_format`). Bản kiểu cũ lưu trước đó (`tutor-script/1`) vẫn đọc được (`as_authoring` chuyển ngược nếu đủ cấu trúc), chốt được và bỏ được; Web báo và cho bỏ nếu bản đó còn dở không chuyển được.

**Đưa tài liệu soạn sang bài khác (GĐ9 bước 9.2).** Ba đường vào cùng một hộp thoại rà trên trang soạn của bài nhận: “Sao chép sang bài khác” trên trang phiên bản (chọn bài nhận rồi mở trang soạn của bài đó), “Nhập JSON” trên trang soạn (file do “Xuất JSON” của trang soạn hoặc trang phiên bản tạo; kịch bản chạy `tutor-script` bị từ chối kèm lời nhắc). `authoring-transfer-preview` không lưu gì: đổi trang tính theo `sheet_map` (trang mở đầu, nhóm, khối, điều kiện), sửa địa chỉ theo `range_map` (khóa là JSON pointer trong tài liệu soạn, như `locations[].path`), đặt tên bài theo bài nhận, rồi báo từng chỗ lệch với file đề, đáp án của bài nhận: trang tính không có (lỗi), vùng ngoài vùng dữ liệu (cảnh báo); điều kiện so với đáp án rà trên file đáp án, điều kiện toàn bài trên cả hai. Web hiện chỗ lệch theo bước, khối, trường; đổi trang tính thì rà lại ngay, sửa địa chỉ thì bấm “Kiểm lại”. Còn lỗi thì chưa áp dụng được; áp dụng thay bản đang soạn (hỏi lại nếu đã có bước, hoàn tác được). Lỗi biên dịch còn lại được báo trước và sửa trên trang soạn như mọi bản đang soạn. API v1 cũ `script-transfer-preview` (kịch bản chạy) giữ nguyên.

**Gợi ý bước từ đề và đáp án (GĐ9 bước 9.3), không gọi LLM.** `excel_core.authoring.suggest` xếp mỗi thay đổi của diff đề → đáp án vào một loại việc và dựng thành bước: định dạng kiểu dữ liệu (Text, Date, Number… — làm trước khi nhập, mỗi loại một bước), nhập dữ liệu, công thức (mỗi vùng một bước: Nhập công thức ở ô đầu và Sao chép công thức khi cả vùng cùng công thức R1C1, kể cả công thức không hàm như `=B12+1`; khi đó thêm điều kiện `formula_consistent`), sắp xếp (các dòng chỉ đổi chỗ: tìm cột khóa và chiều để `sorted_by` đạt trên đáp án, trượt trên đề), định dạng, ẩn/đổi cỡ dòng cột, lọc (bộ lọc và các dòng bị ẩn theo nó), biểu đồ, trang in (gộp mọi thay đổi trang in, thêm `header_footer`), thêm trang tính. Trong một trang tính: thêm trang tính trước; các việc theo vùng ô (kiểu dữ liệu → nhập → công thức → định dạng) gom theo từng bảng — dải dòng chồng, kề hoặc cách một dòng trống — tên bước ghi “(dòng a–b)” khi trang có nhiều bảng; sau cùng là sắp xếp, dòng/cột, lọc, biểu đồ, trang in. Mỗi bước có khối Yêu cầu bước (nhãn theo dòng đầu của tiêu đề cột khi có, tối đa 40 ký tự; vùng nhiều cột ghi “cột Mã NV đến Số CCCD”; ô ngay trên cũng là ô học viên làm thì tìm tiêu đề cao hơn), vùng làm bài (vùng cùng cột liền nhau gộp một lần chọn; với định dạng chỉ gộp vùng có cùng thay đổi, không gộp vùng gộp ô) kèm thao tác dẫn: kiểu dữ liệu qua Format Cells (nút mở rộng nhóm Number → loại → số thập phân hoặc kiểu ngày → OK), căn lề bằng nút ở thẻ Home (chỉ thuộc tính khác đề, vì bấm lại nút đang bật sẽ tắt nó), chiều cao dòng/độ rộng cột qua Home → Format; vùng có gộp ô, phông, nền hoặc viền: một việc có sẵn nút thì một nút thẻ Home (Merge Cells, Fill Color, In đậm, All Borders/Outside Borders/một cạnh), nhiều việc thì một lượt Format Cells (thẻ Alignment: căn lề, Wrap text, Merge cells; Font: phông, kiểu, cỡ, gạch chân, màu; Border: kiểu nét, Outline/Inside hoặc từng cạnh; Fill: ô màu chuẩn hoặc More Colors với mã RGB; OK) để Desktop dẫn lần lượt từng điều khiển; trang in qua hộp thoại Page Setup (hướng giấy, khổ giấy, Fit to và số trang, căn giữa ngang, Print area ở thẻ Sheet, OK), vùng in chỉ là vùng mục tiêu. Giữa hai vùng có Red Flag kiểm vùng trước; bước được chia sao cho mọi vùng đều vào luồng (tối đa 18 thao tác, 8 cờ, 10 vùng một bước) — trước đây vùng vượt ngân sách hoặc vùng chỉ có phông/nền/viền chỉ được khoanh mục tiêu, gia sư dẫn “Chọn vùng” rồi đứng yên (bài 14); phản hồi theo mã lỗi cho lỗi hay gặp (lỡ gõ trước khi định dạng, mất số 0 đầu, ngày gõ sai thứ tự; ở bước công thức: gõ cứng kết quả, không dùng hàm yêu cầu, cộng từng ô bằng dấu + khi hàm là hàm tổng hợp, sao chép không đồng nhất hoặc thiếu dấu $ — Desktop chỉ nêu được lỗi cách làm công thức qua phản hồi này); khối Kiểm chứng gồm điều kiện của `suggest_checks` (đạt trên đáp án, chưa đạt trên đề; ẩn/cỡ dòng cột kiểm ở dòng 1 và cột A nên diff đọc thêm cấu trúc ở đó khi bảng không bắt đầu từ A1; công thức kiểm mức 1–2 và giá trị, mức 3 thêm bằng “Lấy từ đáp án”). Gợi ý cấp 1–2 để trống cho giảng viên viết. Bước thêm trang tính đứng đầu bài (bước sau có thể làm trên trang mới) và thuộc nhóm của trang mặc định; nội dung học viên dựng trên trang mới (bài tạo bảng) được gợi ý bằng cách so với trang trống: ô General, không viền, không tô, phông nền là phông hay gặp nhất của trang, trang in mặc định của Excel. Chiều cao dòng lệch ≤ 2 pt (13,8 ↔ 15 khi hai file lưu trên hai máy) là nhiễu, không thành bước. Vùng đọc của hai file là vùng có nội dung (`content_range`): trang lưu định dạng cho cả A1:Z1000 (xuất từ Google Sheets) chỉ đọc phần có giá trị hoặc có viền, nền, định dạng số, căn lề khác nền của trang. Ô bị gộp (không phải ô đầu vùng gộp) chỉ so viền trên khung ngoài vùng gộp, không so giá trị, phông, nền, căn lề vì Excel hiện của ô đầu; điều kiện `border` cũng không chấm cạnh nằm trong vùng gộp. Điều kiện trang in chỉ kiểm phần đáp án khác đề. Số seri đổi sang kiểu ngày (cùng giá trị) là thay đổi định dạng số. Đổi phông của ô trống ở cả đề lẫn đáp án không phải thay đổi (phông ô trống không hiện; openpyxl còn đọc phông mặc định thay vì phông của định dạng cả dòng/cột). Chèn/xóa dòng cột (cần khối Thao tác cấu trúc), mọi thay đổi khác trên trang tính đó (tọa độ đã dời), thay đổi không suy ra được điều kiện và phần vượt 60 bước nằm trong `skipped` kèm lý do. Web: nút “Gợi ý từ đề/đáp án” trên trang soạn, chọn bước rồi chèn bản sao (mã mới) vào cuối nhóm trang tính của từng bước. API `script-suggestions` (từng thay đổi kèm điều kiện v1) vẫn dùng cho “Lấy từ đáp án” của Red Flag.

**Soạn bằng cách làm mẫu trên Excel (T6.13), không gọi LLM.** Nút “Ghi thao tác trên Excel” trên trang soạn hiện lệnh `python -m tutor_desktop --record <id bài>`. Desktop mở bản làm việc của file đề, ghi thao tác của giảng viên: vùng chọn, nhập/sửa ô, chuyển và thêm trang tính qua sự kiện COM (SheetSelectionChange, SheetChange, SheetActivate, WorkbookNewSheet); nút Ribbon, mục menu, tab và điều khiển hộp thoại qua UIA của phần tử dưới chuột lúc nhấn, tra theo `ribbon_catalog.json` và `dialogs.json`. `excel_core.authoring.record.add_action` gộp thao tác (vùng chọn liên tiếp giữ vùng cuối; ô tự nhảy sau Enter khi đang nhập bị bỏ; nhập liền nhiều ô thành một vùng; Cancel bỏ thao tác trong hộp thoại và nút mở nó). “Ghi nhận bước” lưu bản sao trạng thái (`SaveCopyAs`); `build_steps(thao tác, trước, sau)` dựng bước: khối `task` (tên, lời yêu cầu theo `suggest_steps(trước, sau)`, giảng viên sửa trước khi lưu), khối `range`/`ribbon`/`dialog`/`sheet` theo đúng thứ tự thao tác, công thức lấy từ trạng thái sau bước (khối `formula` ở ô đầu, `fill` khi cả vùng cùng công thức R1C1, thay cho các lần chọn ô đó), Red Flag trước mỗi vùng/ô công thức mới (tối đa 8): đoạn có bấm công cụ dùng điều kiện `actions_done` (đã làm đủ chuỗi thao tác theo đúng thứ tự, Desktop theo dõi khi dẫn; bộ biên dịch điền `through` theo vị trí khối), đoạn gõ dữ liệu/công thức dùng điều kiện giá trị, công thức của `suggest_steps` ghi sẵn theo trạng thái làm mẫu (không so với file đáp án của bài); cuối bước `verify` gồm `actions_done` cả chuỗi. Thêm trang tính rồi làm trên trang đó thành hai bước (`build_steps`). Desktop đọc bản đang soạn mới nhất, thêm bước vào cuối nhóm trang tính của nó (mã khối, mã bước `ghi_n` không trùng; chưa có bản thì tạo mới), `PUT` với `expected_token` vừa đọc (409 thì đọc lại, thử một lần nữa); Web bấm “Ghi xong: tải bản mới nhất” (`reloadLatest`). Phím tắt không thành thao tác dẫn; chèn/xóa dòng cột nằm trong danh sách chưa soạn được như phần gợi ý.

**Trang phiên bản** (`/scripts/{id}`) chỉ để xem và chạy thử; nút “Sửa bản này” gọi `from-version` rồi mở trang soạn. `GET /scripts/{id}` luôn trả `authoring` (bản cũ được chuyển ngược khi đọc, không ghi lại), nên Web không còn đường suy ngược kịch bản v1 → sơ đồ (bước 2.5). Khối chưa có biểu mẫu (`verify`, `confirm`, `question`, `raw`) hiện chỉ đọc trên sơ đồ cho tới GĐ2–3.

```json
// DraftOut
{
  "edit_token": "1f0c…",
  "updated_at": "2026-12-03T08:15:00Z",
  "saved_count": 37,
  "base_version_id": null,
  "content": { "format": "authoring/1", "…": "…" },
  "compiled_ok": false,
  "issues": [{ "level": "error", "code": "range_invalid", "path": "…", "block_id": "b1k9x2a", "message": "…" }]
}
```

- **Gửi lặp:** PUT cùng nội dung với bản đã lưu trả lại bản đó, không đổi `edit_token` (giữ hành vi hiện có).
- **Hai tab:** tab có `expected_token` cũ nhận 409; Web giữ nội dung đang nhập, hỏi "Tải bản mới nhất" hay "Ghi đè bằng bản của tôi" (ghi đè = PUT lại với token mới nhất).
- **Phiên bản gốc thay đổi:** nếu `base_version_id` đã được duyệt hoặc phát hành trong lúc sửa, finalize vẫn tạo phiên bản mới (trạng thái nháp) với `parent_version_id = base_version_id`.

## 7. Web

- Trạng thái trình soạn = tài liệu soạn trong bộ nhớ + `edit_token` + `issues` từ lần lưu gần nhất.
- Tự lưu 800 ms sau lần sửa cuối, một yêu cầu một lúc; trạng thái "Đang lưu / Đã lưu lúc … / Lỗi lưu (thử lại)"; nút "Lưu ngay".
- Hoàn tác/làm lại: ngăn xếp 100 bản tài liệu trong bộ nhớ, không gửi lên máy chủ, mất khi đóng trang (đã lưu thì không mất dữ liệu).
- Lần đầu mở bài mà trình duyệt còn khóa `tutor-step-nodes-v2:*` của trình soạn cũ: hỏi giảng viên có nhập vào bản đang soạn không, nhập xong xóa khóa. Sau GĐ1, CI chặn mọi `localStorage` trong `features/script-editor`.
- Danh mục (`/catalog/*`) tải một lần mỗi phiên, kèm phiên bản danh mục.

## 7a. Danh mục dùng chung (cập nhật bước 2.3)

Danh mục lệnh Ribbon (`excel_core/data/ribbon_catalog.json`) và danh mục loại điều kiện được Web đọc **trực tiếp
từ file dữ liệu của `excel_core` lúc build** (alias `@excel-data`), cùng file mà Desktop dùng. Vì vậy chưa cần
API `/catalog/ribbon`, `/catalog/checks` như dự kiến ở quyết định D5: dữ liệu vẫn chỉ có một nguồn. API chỉ cần
khi danh mục được sửa lúc chạy (giai đoạn 9, quản lý danh mục).

Khối `verify`, `confirm`, `question` có biểu mẫu từ bước 2.3; chỉ còn `raw` là chỉ đọc (quyết định Q3).

## 8. Kiểm thử bắt buộc

| Thứ | Nơi | Nội dung |
|---|---|---|
| Lược đồ tài liệu soạn | `schemas/authoring/v1/examples/` | Ví dụ hợp lệ, cả bản đang soạn thiếu trường |
| Biên dịch | `schemas/authoring/v1/conformance/compile.json` | Đầu vào → kịch bản mong đợi hoặc danh sách `code` + `path` |
| Khứ hồi | `packages/excel_core/tests/authoring/` | `compile(decompile(s)) == s` trên ví dụ v1 và dữ liệu thử |
| API | `apps/backend/tests/test_script_draft_api.py` | Quyền, 409, gửi lặp, 413, finalize có lỗi, mở từ phiên bản |
| Web | Vitest + Playwright | Tải lại vẫn còn khối dở, hai tab, mất mạng, không dùng `localStorage` |
| Dữ liệu thử | `packages/excel_core/tests/fixtures/authoring/` | 8 nhóm bài, bài làm đúng/sai (đã có từ bước 0.3) |

## 9. Quyết định đã chốt (28/11/2026, trưởng nhóm; GVHD xác nhận khi duyệt PR)

| # | Câu hỏi | Quyết định | Lý do |
|---|---|---|---|
| Q1 | Nhiều giảng viên cùng soạn một bản? | **Không.** Mỗi người một bản đang soạn cho mỗi bài; muốn tiếp tục bài của người khác thì mở từ phiên bản đã lưu của họ (`from-version`) | Tránh phải làm sửa đồng thời theo thời gian thực; phạm vi đề tài không cần |
| Q2 | Gửi duyệt có bắt buộc tự kiểm tầng 3 đạt? | **Không bắt buộc, nhưng phải có ghi chú miễn trừ** cho từng điều kiện chưa đạt; người duyệt thấy rõ danh sách miễn trừ | Có điều kiện chỉ kiểm được trên Excel thật (in PDF, chọn vùng, câu trả lời) |
| Q3 | Khối `raw` có cho sửa JSON trực tiếp? | **Không.** Khối `raw` chỉ đọc, có nút xóa; khi đã có khối tương ứng thì có nút "Chuyển thành khối" | Giữ đúng mục tiêu "không bắt sửa JSON" (FR-W08); tránh lỗi khó thấy |
| Q4 | Một bài Excel dài (nhiều bảng) soạn trong một bài hay tách nhiều bài? (04/12/2026) | **Một bài Excel là một bài, soạn trọn trong một giao diện.** Tối đa 60 bước mỗi bài (`steps.maxItems` của lược đồ v1 và của một nhóm trong `authoring/1`, nâng từ 30). Desktop mỗi lượt chấm đọc bước hiện tại, điều kiện toàn bài và 8 điều kiện của bước đã xong (xoay vòng), không đọc lại mọi bước đã xong | THVP02 Bài 14 (4 bảng trên 4 trang mới) cần 38 bước; bài khác của bộ THVP02 ≤ 19. Đọc lại mọi bước đã xong mỗi lượt làm Desktop chậm tới 20 s ở cuối bài dài; xoay vòng còn 0,2–6 s, bước cũ bị phá vẫn được phát hiện sau vài lượt |
