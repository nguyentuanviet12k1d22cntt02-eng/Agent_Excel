# Kế hoạch xây dựng lại trình soạn kịch bản thủ công

**Lập ngày 28/11/2026.** Thiết kế chi tiết: [soan-thu-cong.md](../thiet-ke/soan-thu-cong.md). Kế hoạch này chi tiết hóa mục 6–8 của [kế hoạch soạn bài thủ công](ke-hoach-soan-bai-thu-cong.md) thành các bước làm được ngay. Mỗi bước có phần **kiểm thử ngay** phải đạt trước khi sang bước sau. Trạng thái chung vẫn theo dõi ở [kế hoạch triển khai](ke-hoach-trien-khai.md) (task T6.8–T6.12, T5.9, T7.6–T7.7, T8.6).

## 1. Vì sao phải làm lại

Rà soát code ngày 28/11/2026 (nhánh `feature/T7.7-dong-bo-huong-dan`) cho thấy:

| # | Vấn đề | Chỗ trong code |
|---|---|---|
| 1 | Sơ đồ nội dung của bước (các khối) chỉ lưu trong `localStorage` của trình duyệt. Đổi máy, đổi trình duyệt hoặc xóa dữ liệu duyệt web thì mất khối chưa hoàn chỉnh. Khóa của bản nháp chỉ theo bài nên hai người soạn có thể đè nhau | `apps/web/src/features/script-editor/stepContentNodes.ts` (`stepNodesStorageKey`, `saveStepNodeMap`) |
| 2 | Sơ đồ được **suy ngược** từ kịch bản v1 nên mất thông tin: vùng nguồn, thứ tự khối, khối chưa đủ trường. Bước có `guide` chọn cột/dòng hay `observe` thì sơ đồ hiện trống và không sửa được | `resolveStepNodes`, `isFlowGuide` |
| 3 | Sửa một phiên bản đã lưu không có lưu dở trên máy chủ, chỉ giữ trong bộ nhớ trang | `ScriptEditorPage.tsx` (nhánh `version`) |
| 4 | Không soạn được gợi ý 4 cấp, phản hồi theo mã lỗi, tín hiệu, nguồn trích dẫn, điều kiện toàn bài, màn hình hoàn thành, kỹ năng. Bước mới mang 4 câu gợi ý mặc định chung chung | `useScriptDraft.ts` (`insertStep`) |
| 5 | Chưa có khối chọn cột/dòng, thao tác cấu trúc (`operation`), nhập công thức, sao chép công thức, thao tác trong hộp thoại | `guideItemOf`, lược đồ `guide_item` |
| 6 | Chưa soạn được quy trình dùng hàm: không khai báo tham số, không phản hồi theo tham số, "Lấy từ đáp án" chỉ đề xuất `is_formula` + `value_equals` | `excel_core/script/suggestions.py` |
| 7 | Web đã bỏ tự kiểm trên file khi lưu; tiêu chí sai chỉ lộ ra khi chạy Desktop. Chưa ghi kết quả chạy thử Desktop theo phiên bản | commit `2fe404c` |
| 8 | Watcher Desktop sập khi `guide` sai định dạng (xfail PH-12): mở rộng loại thao tác mà chưa sửa thì rủi ro cao | `apps/desktop/tests/test_guide_matrix.py` |

## 2. Quyết định thiết kế

| Mã | Quyết định | Lý do | Phương án đã cân nhắc |
|---|---|---|---|
| **D1** | Có hai loại tài liệu. **Tài liệu soạn** (`authoring`, lược đồ mới `schemas/authoring/v1/`) là thứ giảng viên sửa, lưu đúng như trên màn hình kể cả khối chưa đủ trường. **Kịch bản chạy** (`tutor-script` v1) là kết quả biên dịch, Desktop chỉ đọc loại này | Hết suy ngược, không mất dữ liệu; kịch bản chạy giữ chặt chẽ | Nhét dữ liệu giao diện vào kịch bản v1: làm bẩn hợp đồng với Desktop, lược đồ đang cấm trường lạ |
| **D2** | **Chỉ một bộ biên dịch**, viết bằng Python trong `packages/excel_core/src/excel_core/authoring/`. Web không tự biên dịch; mỗi lần lưu dở, Backend trả về lỗi đã gắn với khối và trường | Một nguồn sự thật, không phải giữ hai bản TS/Python khớp nhau | Biên dịch cả ở Web: phản hồi nhanh hơn ~100 ms nhưng phải đồng bộ hai bản |
| **D3** | Toàn bộ trạng thái soạn lưu trong CSDL: `script_drafts.content` (tài liệu soạn) và cột mới `script_versions.authoring`. Web **không dùng `localStorage`** cho nội dung soạn. Chỉ còn hoàn tác/làm lại nằm trong bộ nhớ trang | Yêu cầu lưu trữ thật, mở lại ở máy khác vẫn đủ | — |
| **D4** | Mở rộng lược đồ kịch bản **trong v1, chỉ thêm** (loại thao tác và loại điều kiện mới, trường tùy chọn) theo [lược đồ kịch bản §4.1](../thiet-ke/luoc-do-kich-ban.md). Desktop gặp loại lạ thì bỏ qua và báo, không sập | Kịch bản cũ vẫn hợp lệ; Desktop chưa phát cho học viên | Lên v2: tốn công chuyển đổi, chưa cần |
| **D5** | Danh mục dùng chung (loại điều kiện + mã lỗi, lệnh Ribbon, hộp thoại, hàm Excel) là **file dữ liệu có phiên bản trong `excel_core/data/`**, Backend phát qua API `/catalog/*`. Mẫu kịch bản (do người dùng tạo) mới là bảng CSDL | Danh mục đi cùng bộ chấm, CI kiểm được độ phủ | Bảng CSDL cho danh mục: khó giữ khớp với code chấm |
| **D6** | Bước nào làm sau khi đã có bằng chứng: hộp thoại và theo dõi lúc đang gõ công thức phải qua **spike có giới hạn thời gian** trước khi đưa vào lược đồ | Hai việc này phụ thuộc UI Automation, chưa đo | — |

### 2.1. Mô hình tài liệu soạn (`authoring` v1)

```
AuthoringDoc
├─ format: "authoring/1"
├─ exercise: { title, summary, sheet, skills[] }          (mã bài do hệ thống gắn)
├─ references[]: { id, kind, title, location, quote, textbook_chunk_id? }
├─ global_checks[]: Criterion
├─ completion: { message, criteria[]: { text, step_ids[] } }
└─ groups[]: { id, sheet, steps[] }                        (nhóm theo trang tính, theo thứ tự)
   └─ Step: { id, title, skills[], reference_ids[],
              blocks[]: Block,                              (thứ tự đúng như trên sơ đồ)
              hints: { 1..4: { text, reference_ids[], auto: bool } },
              feedback[]: { code, message, severity },
              signals: { idle_seconds?, immediate_codes[], max_auto_level? } }

Block = { id, kind, ...trường theo loại }   — được phép thiếu trường khi còn là bản đang soạn
kind: task | notice | sheet | range | select_lines | ribbon | observe | operation
      | formula | fill | dialog | checkpoint | confirm | question | raw
```

- Mỗi khối có `id` ổn định (`blk_<chuỗi>`), lỗi biên dịch trỏ về `groups/<g>/steps/<s>/blocks/<id>/<trường>`.
- `raw` giữ nguyên phần kịch bản cũ không chuyển được sang khối (chỉ đọc, có nút "Chuyển thành khối" khi đã hỗ trợ), bảo đảm chuyển đổi không làm mất dữ liệu.
- Gợi ý có cờ `auto`: cấp 3 (vùng khoanh) và cấp 4 (các thao tác) được sinh từ khối cho tới khi giảng viên tự sửa.

### 2.2. Biên dịch `authoring → tutor-script v1`

| Khối | Sinh ra trong kịch bản chạy |
|---|---|
| `task`, `notice` | `step.task` (+ `task_anchor`), `step.notices[]` |
| `sheet` | `guide: select_sheet`; tùy chọn Thêm trang tính mới → `guide: add_sheet` |
| `range` (vai trò mục tiêu) | `targets.cells[]` + `guide: select_cells`; vai trò nguồn chỉ vào `targets.cells[]` |
| `select_lines` | `guide: select` (trục cột/dòng, cho phép không liền nhau) |
| `ribbon`, `observe` | `targets.ui[]` + `guide: click` / `observe` |
| `operation` | `step.operation` + điều kiện trạng thái sau thao tác (mô phỏng bằng `excel_core.procedure`) |
| `formula` | `guide: enter_formula` (mới) + `is_formula`, `formula_uses_function`, `formula_arguments` (mới), `value_equals` theo lựa chọn |
| `fill` | `guide: fill` (mới) + `formula_consistent` |
| `dialog` | `guide: dialog` (mới, sau spike) |
| `checkpoint` | `step.checkpoints[]` với `after` = số thao tác đứng trước + điều kiện của cờ |
| `confirm`, `question` | `observation_only`, `learner_answer` |

Biên dịch tất định: cùng tài liệu ra cùng JSON (sắp khóa ổn định, id điều kiện sinh theo id khối). Đi kèm `decompile(tutor-script) → authoring` để mở các phiên bản cũ; phần không nhận ra thành khối `raw`.

### 2.3. Thay đổi CSDL (migration `0003_authoring`)

| Bảng | Thay đổi |
|---|---|
| `script_drafts` | Thêm `format` (`authoring/1`), `base_version_id` (FK `script_versions`, null = soạn mới), `compiled` (JSON, null khi chưa biên dịch được), `issues` (JSON), `saved_count`. Giữ khóa (`exercise_id`, `author_id`) và `edit_token` hiện có. Hàng cũ đặt `format = tutor-script/1`, được `decompile` khi đọc và ghi lại dạng `authoring/1` ở lần lưu kế tiếp (migration không import `excel_core`) |
| `script_versions` | Thêm `authoring` (JSON, null với bản cũ, mở bản cũ thì `decompile`) |
| `script_preview_runs` (mới, bước 8.3) | `id`, `version_id`, `user_id`, `started_at`, `finished_at`, `excel_build`, `ui_language`, `results` (JSON theo bước/khối) |
| `script_templates` (mới, giai đoạn 9) | `id`, `title`, `skills`, `authoring`, `created_by`, `created_at`, `archived_at` |

### 2.4. API (cập nhật `docs/thiet-ke/openapi.yaml`, chạy `npm run gen:api`)

| Phương thức | Đường dẫn | Ghi chú |
|---|---|---|
| GET | `/exercises/{id}/script-draft` | Trả tài liệu soạn, `edit_token`, `issues`, `compiled_ok`, `base_version_id` |
| PUT | `/exercises/{id}/script-draft` | Lưu dở. Kiểm kiểu và giới hạn (1 MB), biên dịch, trả lỗi gắn khối. Sai `expected_token` → 409 `script_draft_conflict`. Gửi lặp cùng nội dung → trả bản đã lưu |
| POST | `/exercises/{id}/script-draft/from-version/{version_id}` | Mở một phiên bản để sửa: tạo bản đang soạn có `base_version_id`. Đang có bản dở khác thì 409, kèm lựa chọn ghi đè |
| DELETE | `/exercises/{id}/script-draft` | Bỏ bản đang soạn |
| POST | `/exercises/{id}/script-draft/finalize` | Biên dịch ở máy chủ, bắt buộc qua tầng 1–2, lưu phiên bản mới với `content` + `authoring`, `parent_version_id = base_version_id` |
| POST | `/exercises/{id}/script-draft/self-check` | Tự kiểm tầng 3 trên file đề/đáp án **không cần lưu phiên bản**, lỗi gắn khối |
| GET | `/catalog/checks`, `/catalog/ribbon`, `/catalog/functions`, `/catalog/dialogs` | Danh mục từ `excel_core/data/` kèm phiên bản danh mục |
| POST/GET | `/scripts/{version_id}/preview-runs` | Desktop ghi, Web đọc kết quả chạy thử (bước 8.3) |

## 3. Quy tắc làm và kiểm thử cho mọi bước

1. Mỗi bước là **một nhánh và một PR** (`feature/<mã-task>-<mô-tả>`), commit `T6.x: ...`. PR không gộp nhiều bước.
2. Trước khi mở PR, chạy đủ:
   ```powershell
   .venv\Scripts\ruff format --check .
   .venv\Scripts\ruff check .
   .venv\Scripts\pytest
   cd apps\web; npm run check:api; npm run lint; npm test; npm run build
   ```
3. Bước có chạm Desktop hoặc COM: chạy thêm `EXCEL_TESTS=1` trên máy có Excel và ghi kết quả vào mô tả PR.
4. Bước có lỗi đã biết: viết test `xfail(strict=True)` trước, sửa xong thì bỏ `xfail`.
5. "Xong khi" của bước là điều kiện để sang bước sau. Ghi trạng thái vào cột TT của task tương ứng.
6. Dữ liệu thử đưa vào repo do nhóm tự tạo (repo public), sinh bằng script để tái tạo được.

## 4. Các bước triển khai

Ước lượng tính theo ngày công của một người. Cột **Kiểm thử ngay** nêu test phải viết và chạy trong chính bước đó.

### Giai đoạn 0 — Dọn nền (≈ 4 ngày)

| Bước | Việc | Kiểm thử ngay | Xong khi |
|---|---|---|---|
| **0.1** | Commit phần đang dở trên `feature/T7.7-dong-bo-huong-dan`, tách và merge các nhánh chồng nhau (T5.5, T5.9, T7.6, T7.7, T7.8) vào `main` qua PR | Toàn bộ lệnh ở mục 3 trên `main` sau mỗi lần merge | `git branch --no-merged main` chỉ còn nhánh đang làm |
| **0.2** | Sửa PH-12: `parse_guide` và watcher bỏ qua mục `guide` hỏng hoặc có `action` lạ, ghi log, hiện "Thao tác này chưa hỗ trợ" thay vì sập | Bỏ `xfail` hai ca PH-12 trong `test_guide_matrix.py`; thêm ca `action` chưa biết | Watcher chạy tiếp với kịch bản có mục lạ |
| **0.3** | Bộ dữ liệu thử tự tạo cho 8 nhóm bài của ma trận nghiệm thu: `scripts/build_authoring_fixtures.py` sinh cặp đề/đáp án + bài làm đúng/sai vào `packages/excel_core/tests/fixtures/authoring/` | `packages/excel_core/tests/test_authoring_fixtures.py` kiểm mỗi cặp có diff đúng loại thay đổi mong đợi | Đủ 8 nhóm, mỗi nhóm có bài làm đúng và ít nhất 2 bài làm sai |
| **0.4** | Viết `docs/thiet-ke/soan-thu-cong.md` từ mục 2 của tài liệu này (mô hình, bảng biên dịch, CSDL, API), trình nhóm và GVHD | Review chéo trong PR | Thiết kế được duyệt, ghi biên bản |

**Tiến độ GĐ0 (28/11/2026):** 0.1 đã commit phần dở, các nhánh chờ mở PR theo thứ tự chồng nhau; 0.2 xong trên `feature/T7.7-guide-hong-khong-sap`; 0.3 xong trên `feature/T6.9-du-lieu-thu-soan` (42 file, 67 ca test đạt); 0.4 có bản nháp [soan-thu-cong.md](../thiet-ke/soan-thu-cong.md), chờ nhóm và GVHD duyệt.

### Giai đoạn 1 — Mô hình dữ liệu và lưu trữ thật (T6.8, ≈ 11 ngày)

| Bước | Việc | Kiểm thử ngay | Xong khi |
|---|---|---|---|
| **1.1** | Lược đồ `schemas/authoring/v1/authoring.schema.json` cho các khối đang có (`task`, `notice`, `sheet`, `range`, `ribbon`, `checkpoint`, `confirm`, `question`, `raw`) + gợi ý, phản hồi, tín hiệu, phần toàn bài. Ví dụ trong `examples/` | `test_authoring_schema.py`: ví dụ hợp lệ; tài liệu thiếu trường khối vẫn hợp lệ ở chế độ đang soạn | Lược đồ có `description` tiếng Việt cho mọi trường |
| **1.2** | `excel_core/authoring/compile.py`: biên dịch theo bảng 2.2 cho các khối ở 1.1, trả `(script, issues)` với đường dẫn tới khối | Bộ ca dùng chung `schemas/authoring/v1/conformance/compile.json` (đầu vào → kịch bản hoặc lỗi mong đợi), test tất định (biên dịch 2 lần ra cùng JSON), kịch bản sinh ra qua tầng 1–2 hiện có | Mọi ca conformance đạt; b09, b22 biên dịch ra kịch bản hợp lệ |
| **1.3** | `excel_core/authoring/decompile.py`: kịch bản v1 → tài liệu soạn; phần không nhận ra thành `raw` | Thuộc tính khứ hồi: `compile(decompile(s)) == s` cho 2 ví dụ v1, các kịch bản trong `tests/fixtures`, và kịch bản bài 06 có `select`/`operation` (giữ ở `raw`) | Không ca nào mất dữ liệu |
| **1.4** | Migration `0003_authoring` theo bảng 2.3 (chưa có `script_preview_runs`, `script_templates`), hàng cũ đánh dấu `format = tutor-script/1` | Test migration lên/xuống trên SQLite và PostgreSQL 16 (job CI có sẵn); test đọc một bản nháp v1 cũ ra tài liệu soạn và lưu lại thành `authoring/1` | `alembic upgrade head` và `downgrade -1` chạy sạch |
| **1.5** | API bản đang soạn theo bảng 2.4 (GET, PUT, from-version, DELETE, finalize); cập nhật `openapi.yaml`, `npm run gen:api` | `apps/backend/tests/test_script_draft_api.py`: quyền (học viên 403, giảng viên A không đọc bản của B), 409 khi hai tab, gửi lặp không tạo token mới, quá 1 MB → 413/422, finalize có lỗi → 422 kèm danh sách, finalize đặt `parent_version_id`; chạy với biến môi trường LLM trống | Mọi ca đạt; `npm run check:api` đạt |
| **1.6** | Web: lớp lưu mới `useAuthoringDraft` dùng API 1.5, **xóa toàn bộ `localStorage` của trình soạn**. Trạng thái "Đang lưu / Đã lưu / Lỗi lưu", nút "Lưu ngay", hộp xung đột (tải bản mới hoặc giữ bản của tôi), thử lại khi mất mạng. Lần đầu mở mà trình duyệt còn khóa `tutor-step-nodes-v2:*` thì nhập một lần lên máy chủ rồi xóa khóa | Vitest với API giả có sẵn (`src/test/fakeApi.ts`): tải lại trang vẫn còn khối chưa hoàn chỉnh; hai tab → hộp xung đột; mạng lỗi rồi có lại → lưu thành công; test bắt `localStorage.setItem` không bị gọi với khóa soạn | Không còn `localStorage` trong `features/script-editor` (`grep` trong CI) |
| **1.7** | Hoàn tác/làm lại trong bộ nhớ (lịch sử 100 thao tác, `Ctrl+Z`, `Ctrl+Y`), không đẩy lịch sử lên máy chủ | Vitest: thêm, sửa, xóa khối rồi hoàn tác về đúng tài liệu cũ | — |
| **1.8** | Kiểm thử đầu cuối bằng Playwright (thư viện mới, ghi lý do trong PR): đăng nhập → soạn hai bước → đóng trình duyệt → mở trình duyệt khác → còn đủ → lưu thành phiên bản | `npm run e2e` chạy trên Backend thật (SQLite) trong CI | Ca chạy ổn định 10 lần liên tiếp (`--repeat-each 10`) |

**Tiến độ GĐ1 (28/11/2026):** 1.1 lược đồ `authoring/1` (`feature/T6.8-luoc-do-tai-lieu-soan`); 1.2 bộ biên dịch, 22 ca conformance (`feature/T6.8-bien-dich-tai-lieu-soan`), đo 30 bước ~118 ms trong đó tầng 1–2 của v1 ~80 ms; 1.3 chuyển ngược, khứ hồi khớp 14/14 kịch bản v1 hợp lệ có trên máy và tự kiểm tầng 3 của b22 không đổi (`feature/T6.8-chuyen-nguoc-kich-ban`). 1.4 migration `0003_authoring` (`feature/T6.8-luu-ban-dang-soan`); 1.5 API bản đang soạn: lưu dở biên dịch ngay và trả lỗi gắn khối, mở từ phiên bản, bỏ bản đang soạn, chốt lưu kèm tài liệu soạn, vẫn nhận bản kiểu cũ tới bước 1.6 (`feature/T6.8-api-ban-dang-soan`, 118 test Backend đạt). 1.6 Web chuyển hẳn sang tài liệu soạn trên máy chủ: tự lưu, Lưu ngay, xung đột hai cửa sổ, tự thử lại khi mất mạng, lỗi gắn khối, trang phiên bản chỉ xem và “Sửa bản này”, dọn `localStorage` cũ, Backend thôi nhận bản kiểu cũ (`feature/T6.8-web-tai-lieu-soan`, 106 test Web, 118 test Backend). 1.7 hoàn tác/làm lại trong bộ nhớ, tối đa 100 lần, Ctrl+Z/Ctrl+Y (`feature/T6.8-hoan-tac`); 1.8 Playwright với Backend thật: soạn → đóng trình duyệt → mở trình duyệt khác vẫn đủ kể cả khối dở → chốt bản và tự kiểm tầng 3 đạt; hai trình duyệt cùng sửa; đạt 20/20 lần chạy lặp; job `e2e` trong CI (`feature/T6.8-kiem-thu-dau-cuoi`). **GĐ1 xong.**

### Giai đoạn 2 — Khung trình soạn trên mô hình mới (T6.8, T6.9, ≈ 8 ngày)

| Bước | Việc | Kiểm thử ngay | Xong khi |
|---|---|---|---|
| **2.1** | Sơ đồ kịch bản: nhóm theo trang tính; thêm, đổi tên, xóa, nhân bản bước; kéo đổi thứ tự trong nhóm **và sang nhóm khác**; đổi thứ tự nhóm | Vitest cho từng thao tác trên tài liệu soạn; khứ hồi lưu → tải lại | Thao tác bằng chuột và bàn phím đều được |
| **2.2** | Sơ đồ nội dung bước: thêm, kéo đổi thứ tự, nhân bản, xóa, thu gọn khối; khối thiếu trường có dấu cảnh báo; lỗi từ máy chủ hiện đúng khối/trường; nút "Đến chỗ lỗi" | Vitest: lỗi `.../blocks/blk_x/range` làm sáng đúng ô nhập; xóa khối thì lỗi của nó biến mất sau lần lưu | — |
| **2.3** | Chuyển các khối hiện có sang mô hình mới: Yêu cầu bước, Thông báo, Chọn trang tính, Chọn vùng (mục tiêu/nguồn), Chọn chức năng (bộ chọn Ribbon có tìm kiếm, đọc `/catalog/ribbon`), Red Flag (biểu mẫu tiêu chí, đọc `/catalog/checks`), Xác nhận, Câu hỏi | Chuyển các ca Vitest hiện có của trình soạn (`editorLogic.test.ts`, `scriptEditor.test.tsx`, `ribbonCatalog.test.ts`) sang mô hình mới; thêm ca biên dịch cho từng khối vào conformance 1.2 | Bài 07 (hai trang tính, Hộp Tên, gộp/bỏ gộp) soạn lại hoàn toàn bằng giao diện, chạy thử Desktop dẫn đúng |
| **2.4** | Chọn vùng trên lưới xem trước file đề/đáp án (kéo hai góc, đổi trang tính), nhập tay A1 vẫn được | Vitest: kéo chọn ra đúng địa chỉ, sai trang tính báo tại chỗ | — |
| **2.5** | Xóa code cũ: `resolveStepNodes`, `applyNodesToStep`, `isFlowGuide`, `repairStep`, khóa lưu trình duyệt | `npm test`, `npm run lint` (không còn export thừa) | Không còn đường suy ngược kịch bản → sơ đồ trên Web |

**Tiến độ GĐ2 (30/11/2026):** 2.1 nhân bản bước, kéo bước sang nhóm khác, phím tắt (`feature/T6.8-so-do-kich-ban`); 2.2 nhân bản khối, Mở chỗ cần sửa tới đúng ô (`feature/T6.8-so-do-noi-dung`); 2.3 biểu mẫu Kiểm chứng, Xác nhận, Câu hỏi, tùy chọn vào luồng; bài kiểu bài 07 soạn hoàn toàn bằng giao diện (Playwright) và Desktop chạy thử đi đủ ba bước (`feature/T6.8-bieu-mau-khoi`); 2.4 kéo chọn vùng trên lưới đề/đáp án (`feature/T6.8-chon-vung-luoi`); 2.5 gỡ đường suy ngược, Backend trả tài liệu soạn cho mọi bản (`feature/T6.8-go-suy-nguoc`). **GĐ2 xong.** Toàn bộ GĐ0–GĐ2 đã vào `main` ngày 30/11/2026 (PR #1–#22). Danh mục Ribbon/điều kiện đọc thẳng từ file dữ liệu excel_core, chưa cần API `/catalog/*`.

### Giai đoạn 3 — Phần sư phạm: gợi ý, phản hồi, tín hiệu (T6.9, T7.6, ≈ 8 ngày)

| Bước | Việc | Kiểm thử ngay | Xong khi |
|---|---|---|---|
| **3.1** | Danh mục mã lỗi: mỗi loại điều kiện trong `excel_core/checks/` công bố `CODES` kèm mô tả tiếng Việt; xuất qua `/catalog/checks` | Test CI: mỗi loại trong lược đồ có trong danh mục; mã mà hàm `evaluate` trả ra nằm trong `CODES` (chạy trên fixtures 0.3) | Danh mục khớp [danh mục điều kiện](../thiet-ke/danh-muc-dieu-kien.md) |
| **3.2** | Ô soạn **gợi ý 4 cấp** cho mỗi bước: cấp 1–2 do giảng viên viết; cấp 3 tự khoanh theo khối (`auto`, sửa được); cấp 4 tự ghép từ lời dẫn của các khối (sửa được); gắn nguồn cho từng cấp. Bỏ 4 câu mặc định: biên dịch báo **cảnh báo** khi cấp 1–2 trống | Vitest biểu mẫu; ca conformance: cấp 3 khoanh đúng vùng của khối `range`/`ribbon`; cấp 4 đúng thứ tự khối | Desktop chạy thử hiện đúng chữ giảng viên viết ở cả 4 cấp |
| **3.3** | **Phản hồi theo mã lỗi**: danh sách mã chỉ gồm mã mà điều kiện của bước có thể trả; mức độ lỗi/nhắc nhẹ | Tầng 2 báo `feedback.code` không thuộc điều kiện nào của bước (ca conformance); Vitest gợi ý đúng mã | — |
| **3.4** | **Tín hiệu**: thời gian dừng, mã lỗi báo ngay, cấp gợi ý tự đưa tối đa. Desktop chạy thử áp dụng theo [luật gợi ý](../thiet-ke/luat-goi-y.md) | Test Desktop với đồng hồ giả: dừng quá `idle_seconds` thì lên cấp, không vượt `max_auto_level`; mã trong `immediate_codes` hiện ngay | Giảng viên thấy gia sư tăng cấp đúng khi chạy thử |
| **3.5** | Cảnh báo bước **không có kiểm chứng tự động** (chỉ "Đã xong") khi lưu và khi gửi duyệt | Ca conformance + Vitest | — |

**Tiến độ GĐ3 (30/11/2026):** 3.1 danh mục mã lỗi `excel_core/data/error_codes.json` (56 mã, mô tả tiếng Việt), Python đọc qua `checks.code_descriptions()`, Web qua `errorCodes.ts` (`@excel-data`, chưa cần `/catalog/checks`); test CI: mã có mô tả và ngược lại, mã trả về trên 8 nhóm fixtures 0.3 nằm trong `CODES` (`feature/T6.9-danh-muc-ma-loi`). 3.2 thẻ **Gợi ý 4 cấp** dưới sơ đồ nội dung của bước: cấp 1–2 viết tay, báo khi còn dùng câu mặc định; cấp 3–4 xem trước phần tự sinh (bám bộ biên dịch, Vitest so với 25 bước của conformance), tắt “Tự sinh từ khối” để chọn vị trí khoanh hoặc sửa, thêm, xóa thao tác; cách làm khác; 2 ca conformance mới; Desktop chạy thử hiện đúng chữ giảng viên viết ở cả 4 cấp (`feature/T6.9-goi-y-4-cap`). 3.3 thẻ **Phản hồi theo mã lỗi**: chỉ chọn mã mà điều kiện của bước (và điều kiện chung) trả được, kèm mô tả tiếng Việt; mức lỗi/nhắc nhẹ; mã không còn thuộc bước báo đỏ ngay; 4 ca conformance (hợp lệ, mã không thuộc bước, trùng mã, thiếu lời), Vitest đối chiếu danh sách mã với tầng 2 trên mọi ca (`feature/T6.9-phan-hoi-theo-ma`). 3.4 thẻ **Tín hiệu**: thời gian dừng (15–600 giây), cấp tự đưa tối đa, mã lỗi báo ngay (chỉ mã của bước); Desktop chạy thử áp dụng R1, R3, R8, R11 và giãn cách của luật gợi ý qua `agent/hint_policy.py` (hàm thuần) và `PreviewSession.tick()`, cửa sổ chạy thử hỏi mỗi giây và không tự lên tiếng khi Excel lẫn cửa sổ gia sư đều ở sau; mã báo ngay chưa có phản hồi riêng thì dùng mô tả của danh mục mã lỗi; test đồng hồ giả trên bài 07; 3 ca conformance (`feature/T6.9-tin-hieu`). 3.5 cảnh báo `no_auto_check` cả khi bước chỉ có khối Xác nhận; trang soạn luôn hiện khung các bước chỉ dựa vào Đã xong (có nút Mở bước); khôi phục nút Gửi duyệt/Duyệt/Từ chối/Phát hành trên trang phiên bản (đã mất từ T7.7), Gửi duyệt hỏi lại kèm danh sách bước; Vitest đối chiếu với cảnh báo của bộ biên dịch trên mọi ca conformance (`feature/T6.9-canh-bao-khong-tu-kiem`). **GĐ3 xong.**

### Giai đoạn 4 — Chọn cột/dòng và thao tác cấu trúc (T5.9, T6.9, ≈ 7 ngày)

| Bước | Việc | Kiểm thử ngay | Xong khi |
|---|---|---|---|
| **4.1** | Khối **Chọn cột/dòng** (trục, danh sách cột/dòng, cho phép không liền nhau như D, E, H) và khối **Quan sát nút** (`observe`) | Ca conformance biên dịch/khứ hồi; Vitest biểu mẫu; khối `raw` của bài 06 chuyển được thành khối | — |
| **4.2** | Khối **Thao tác cấu trúc** (ẩn, hiện, chèn, xóa, đổi kích thước): mô phỏng bằng `excel_core.procedure`, hiện trạng thái mong đợi sau thao tác, tự đề xuất Red Flag theo trạng thái đó | Test `excel_core`: trạng thái mô phỏng khớp đáp án bài 06 sau đủ 6 bước; xem lại PH-01, PH-02 (xfail) có ảnh hưởng không | Bài 06 soạn lại hoàn toàn bằng giao diện, tự kiểm đạt |
| **4.3** | Chạy thử bài 06 trên Excel thật: dẫn đúng từng bước, quay lui khi lệch | `EXCEL_TESTS=1 pytest apps/desktop/tests/test_procedure_preview_matrix.py`; xử lý PH-20, PH-21, PH-22 hoặc ghi lý do còn để lại | Kết quả Excel thật ghi trong PR |

**Tiến độ GĐ4 (01/12/2026):** 4.1 khối **Chọn cột/dòng** (`lines`: trục, danh sách cột/dòng, gõ được “D, E, H”, “D:F”, “3-5”) và tùy chọn **Quan sát nút** của khối Ribbon (`observe`); biên dịch, chuyển ngược (bài quy trình b01/bài 06 chỉ còn thao tác cấu trúc ở khối `raw`), 6 ca conformance, Vitest biểu mẫu (`feature/T6.9-khoi-cot-dong`). 4.2 khối **Thao tác cấu trúc** (`operation`: ẩn, hiện, chèn, xóa, đổi kích thước; mỗi bước một khối); `excel_core.script.operation_preview` làm lần lượt các thao tác trên file đề, trả trạng thái sau thao tác và đề xuất điều kiện (ẩn/hiện, kích thước, chữ tiêu đề bị dời), lấy số đo theo đáp án; API `POST /exercises/{id}/operation-preview`; nút “Xem trạng thái sau thao tác”, “Thêm Red Flag với n điều kiện”; mô phỏng đủ 6 bước khớp đáp án b01; bài 06 soạn hoàn toàn bằng giao diện (Playwright với Backend thật) và mẫu `examples/bai-06-quy-trinh.json` tự kiểm đạt. PH-01 (gán độ rộng cột ẩn) và PH-02 (công thức giữ địa chỉ cũ khi chèn) vẫn xfail, không chạm bài 06 vì bài không đổi kích thước cột ẩn và không có công thức ở vùng bị dời (`feature/T6.9-thao-tac-cau-truc`). 4.3 sửa ba lỗi còn để lại: PH-20 (chèn nhầm trong dải cột trống nay báo đúng “chèn cột F khác hướng dẫn”: bộ căn cột nhận chỗ chèn là cột trống liền trước cột có nội dung bị dời), PH-21 (xóa nhầm cột có dữ liệu mà số cột vẫn bằng mong đợi nay báo “xóa cột I khác hướng dẫn”: so thao tác học viên đã làm với thao tác của bước), PH-22 (bước quy trình có điều kiện đạt nhưng bố cục lệch cả trước lẫn sau thì chưa tính đạt, kể cả khi dùng Red Flag). **Excel thật (01/12/2026):** `EXCEL_TESTS=1 pytest apps/desktop/tests packages/excel_core/tests` 868 đạt, 2 bỏ qua (cần `samples/_local`), 5 xfail (PH-01, PH-02 và các ca đã biết); ca mới chạy kịch bản bài 06 biên dịch từ tài liệu soạn trên Excel: qua đủ 5 bước đầu, báo đúng chèn nhầm cột F và xóa nhầm cột I (`feature/T7.7-chay-thu-bai-06`). **GĐ4 xong.**

### Giai đoạn 5 — Quy trình dùng hàm (T6.9, T7.7, ≈ 14 ngày)

| Bước | Việc | Kiểm thử ngay | Xong khi |
|---|---|---|---|
| **5.1** | **Spike S1** (tối đa 2 ngày, `spikes/t6-9-cong-thuc-uia/`): đọc nội dung thanh công thức khi học viên đang gõ qua UI Automation; nhận diện hộp thoại Insert Function và Function Arguments, các ô tham số (Excel tiếng Anh và tiếng Việt) | README spike ghi đọc được gì, độ trễ, giới hạn | Quyết định có làm phản hồi lúc đang gõ (5.7) hay không |
| **5.2** | `excel_core/formula.py`: `function_calls(formula)` tách lời gọi hàm, tham số (kể cả hàm lồng, tham chiếu sheet khác, `$`, chuỗi có dấu phẩy) | Test đơn vị ≥ 30 ca công thức thật lấy từ đáp án các bài mẫu | — |
| **5.3** | Điều kiện mới **`formula_arguments`** (thêm vào lược đồ v1): hàm, danh sách tham số `{vị trí, vùng hoặc giá trị mong đợi, yêu cầu tuyệt đối $}`, so theo R1C1 để áp cho cả vùng đã sao chép. Mã lỗi: `wrong_function`, `argument_missing`, `argument_wrong_range`, `argument_not_absolute`, `argument_wrong_value`, `hard_coded_value` | Test từng mã lỗi trên fixtures nhóm "Công thức" (0.3); ví dụ lược đồ mới trong `examples/`; Desktop gặp loại này với phiên bản cũ thì bỏ qua và báo | Tự kiểm: đạt trên đáp án, trượt trên đề |
| **5.4** | Danh mục hàm `excel_core/data/functions.json`: tên, nhóm (5 nhóm hàm trong phạm vi), mô tả tiếng Việt, tên và kiểu tham số; phát qua `/catalog/functions` | Test CI: mọi hàm dùng trong đáp án các bài mẫu đều có trong danh mục | — |
| **5.5** | "Lấy từ đáp án" cho ô công thức: đề xuất `formula_uses_function` (đúng hàm đang dùng), `formula_consistent` (khi R1C1 giống nhau trong vùng), `formula_arguments` (từ ô đầu vùng); giảng viên chọn mức chặt | Test `suggestions.py` trên b22 và fixtures công thức | Đề xuất trên b22 khớp kịch bản viết tay |
| **5.6** | Khối **Nhập công thức** trên Web: chọn ô/vùng, chọn hàm từ danh mục, từng tham số chọn vùng trên lưới hoặc nhập giá trị, đánh dấu `$`; sinh lời dẫn, gợi ý cấp 2–4 và Red Flag. Khối **Sao chép công thức** (ô nguồn → vùng đích, Fill Handle hoặc Copy/Paste). Thêm `guide: enter_formula` và `guide: fill` vào lược đồ v1 | Ca conformance biên dịch; Vitest biểu mẫu; b22 soạn lại bằng giao diện ra kịch bản qua tự kiểm | b22 và một bài có VLOOKUP hoặc IF soạn hoàn toàn bằng giao diện |
| **5.7** | Desktop: `enter_formula` khoanh ô và hiện mẫu công thức; `fill` khoanh góc Fill Handle của ô nguồn và vùng đích. Nếu spike S1 đạt: đọc thanh công thức lúc đang gõ để báo sai hàm/tham số sớm; nếu không: chấm sau Enter qua `SheetChange` | Test đơn vị `guide.py` cho hai loại mới; `EXCEL_TESTS=1` chạy b22: sai tham số → phản hồi đúng mã lỗi, sửa lại → qua bước | Chạy thử b22 trên Excel thật đạt |
| **5.8** | Hàm lồng nhau: tham số của khối Nhập công thức có thể là "hàm con", biên dịch thành `formula_arguments` lồng; mẫu bước tách nhỏ (IF với AND/OR) | Ca conformance + test `formula_arguments` lồng | Một bài IF lồng AND soạn được |

**Tiến độ GĐ5 (01/12/2026):** 5.1 spike S1 xong ([README](../../spikes/t6-9-cong-thuc-uia/README.md)): UIA đọc được công thức đang gõ ở `FormulaBar`/`CellEdit` (TextPattern, không sót ký tự, trung vị 16–61 ms, tìm theo AutomationId ~180 ms); nhận diện được Insert Function, Function Arguments (lớp `bosa_sdm_XL9`, ô tham số theo tên `Number1`…). **Quyết định: làm phản hồi lúc đang gõ ở 5.7**, chỉ báo lỗi chắc chắn, vẫn chấm sau Enter. Phát hiện thêm: dấu phân cách tham số theo vùng của Windows (máy dùng `;` gõ `,` bị Excel báo lỗi công thức) nên 5.2 phải nhận `;` và lời dẫn phải hiện theo dấu của máy học viên. Chưa thử Excel giao diện tiếng Việt (`feature/T6.9-spike-cong-thuc-uia`). 5.2 `formula.function_calls`/`all_calls`: tách lời gọi hàm và tham số (loại tham số, tham chiếu trong tham số, hàm lồng), bỏ qua dấu phẩy trong chuỗi, tên trang tính có dấu cách, mảng; đọc được công thức gõ dở và dấu phân cách `;`; 39 ca dàn bài, trong đó 14 ca thật từ đáp án file mẫu công khai và kịch bản b22 (bài gốc ở `samples/_local` không đưa lên git nên phần còn lại theo dạng hàm trong phạm vi môn học) (`feature/T6.9-tach-ham-tham-so`). 5.3 điều kiện **`formula_arguments`** (lược đồ v1, chỉ thêm): hàm và tham số theo vị trí (vùng ghi theo ô đầu, dời như khi sao chép, `absolute` bắt buộc `$`; hoặc giá trị). Mã lỗi `hardcoded_value` (dùng lại mã sẵn có thay cho `hard_coded_value` của bản kế hoạch), `wrong_function`, `argument_missing`, `argument_not_absolute`, `argument_wrong_range`, `argument_wrong_value`, `empty`; nhóm file mẫu “Công thức” thêm 4 bài làm sai (dựng lại bằng Excel), mỗi mã lỗi ra đúng; ví dụ `examples/bang-luong-vlookup.json` tự kiểm đạt trên đáp án, trượt trên đề; tiêu chí “Đúng hàm và tham số” trong Red Flag trên Web (`feature/T6.9-dieu-kien-tham-so-ham`). 5.4 danh mục **70 hàm** `excel_core/data/functions.json` theo 5 nhóm (trùng kỹ năng `function_*` của lược đồ v1): mô tả, cú pháp, tham số (tên, kiểu number/range/text/logical/criteria/any, tùy chọn, lặp lại) tiếng Việt; Python đọc qua `function_catalog()`, Web qua `functionCatalog.ts` (`@excel-data`, theo D5 chưa cần `/catalog/functions`), tìm theo tên hoặc mô tả không dấu; test CI: mọi hàm trong đáp án công khai, kịch bản mẫu và kịch bản viết tay đều có trong danh mục (`feature/T6.9-danh-muc-ham`). 5.5 “Lấy từ đáp án” cho ô công thức đề xuất thêm ba mức chặt (ghi trong `description`, Web hiện nhãn): Mức 1 `formula_uses_function` (hàm ngoài cùng, mọi ô cùng hàm), Mức 2 `formula_consistent` (vùng nhiều ô cùng R1C1), Mức 3 `formula_arguments` từ ô đầu (giữ `$` của đáp án; tham số là biểu thức hay hàm lồng bỏ qua tới 5.8); đề xuất trên b22 khớp kịch bản viết tay, VLOOKUP của bộ file “Công thức” ra đúng điều kiện viết tay ở 5.3 (`feature/T6.9-lay-cong-thuc-tu-dap-an`). 5.6 lược đồ v1 thêm `guide: enter_formula` (`range`, `formula` cú pháp tiếng Anh) và `guide: fill` (`from`, `range`, `method` fill_handle/copy_paste); tài liệu soạn thêm khối **Nhập công thức** (`formula`: hàm + tham số theo thứ tự hoặc nguyên văn) và **Sao chép công thức** (`fill`); biên dịch dựng công thức, lời dẫn, đưa ô vào vùng mục tiêu, gợi ý cấp 2 trống thì sinh từ danh mục hàm; chuyển ngược tách công thức một lời gọi hàm thành khối sửa được; 10 ca conformance. Web: biểu mẫu chọn ô, tìm hàm trong danh mục, tham số theo danh mục (vùng/số/chữ/đúng-sai/bỏ trống, “Cố định $”, chọn trên lưới), xem trước theo dấu `;`, nút “Thêm Red Flag kiểm công thức/kiểm sao chép”. **b22 soạn hoàn toàn bằng giao diện** (Playwright, Backend thật, tự kiểm không lỗi); mẫu `examples/b22-cong-thuc.json` và `examples/bang-luong-cong-thuc.json` (VLOOKUP, SUM, IF) tự kiểm đạt, phủ 100% chênh lệch. Desktop gặp hai thao tác mới hiện mục “chưa hỗ trợ” cho tới 5.7 (`feature/T6.9-khoi-nhap-cong-thuc`). 5.7 Desktop dẫn `enter_formula` (khoanh ô, mẫu công thức trong lời dẫn và gợi ý cấp 4 đổi theo dấu phân cách của Excel đang chạy) và `fill` (khoanh nút điền ở góc dưới phải ô nguồn và vùng đích; Copy/Paste thì ô nguồn rồi vùng đích); chỗ đang dẫn tiến theo ô đã có công thức. **Có phản hồi lúc đang gõ** (spike S1 đạt): đọc thanh công thức qua UIA khi đang ở đúng ô, chỉ nhắc lỗi chắc chắn (sai hàm sau khi mở ngoặc, tham số đã gõ xong sai vùng/giá trị, thiếu `$`, thiếu tham số); vẫn chấm sau Enter. Excel thật: b22 soạn bằng khối chạy hết bài, gõ dở sai vùng thì nhắc “Tham số thứ 1 nên là vùng C9:E9.”, Enter sai vùng thì không qua bước với mã `argument_wrong_range`, sửa lại thì qua (`feature/T7.7-dan-nhap-cong-thuc`). 5.8 **hàm lồng nhau**: `formula_arguments` nhận tham số `call` (hàm con, kiểm đệ quy, sai tên → `wrong_function`) và `expression` (như `B2>=5`, so theo R1C1 nên áp cho vùng đã sao chép); khối Nhập công thức có loại tham số “Hàm con” (lồng tới 3 tầng) và “Biểu thức”; gợi ý cấp 2 nêu cả hàm con; **gợi ý cấp 4 tự tách nhỏ** công thức có hàm con (mở `=IF(`, gõ hàm con, từng giá trị, đóng ngoặc), Desktop đổi dấu phân cách cả trong hàm con; “Lấy từ đáp án” mức 3 đề xuất cả biểu thức và hàm con. Bộ file mẫu `ham-long/` (IF lồng AND, Excel tính) và ví dụ `examples/ket-qua-if-and.json` tự kiểm đạt, phủ 100% (`feature/T6.9-ham-long-nhau`). **GĐ5 xong.**

### Giai đoạn 6 — Hộp thoại và menu (T6.10, T7.7, ≈ 8 ngày)

| Bước | Việc | Kiểm thử ngay | Xong khi |
|---|---|---|---|
| **6.1** | **Spike S2** (tối đa 2 ngày): mã UI Automation của Format Cells (các tab Number, Alignment, Border, Fill), Sort, Page Setup, Insert Chart; Excel tiếng Anh và tiếng Việt | README spike + `excel_core/data/dialogs.json` | Danh mục có ít nhất 4 hộp thoại đã kiểm trên Excel thật |
| **6.2** | Thêm `guide: dialog` (hộp thoại, tab, điều khiển) vào lược đồ v1; Desktop khoanh đúng điều khiển trong hộp thoại, đóng hộp thoại thì quay về nút mở | Test đơn vị vị trí dẫn; `EXCEL_TESTS=1` cho Format Cells → Number → Currency | — |
| **6.3** | Khối **Trong hộp thoại** trên Web, chọn từ `/catalog/dialogs` | Ca conformance + Vitest | Bước định dạng số dẫn được qua Format Cells |
| **6.4** | Mục con trong menu thả xuống của thư viện hàm (Math & Trig → SUM…) và menu chuột phải: bổ sung danh mục bằng chế độ ghi nhận UIA của giảng viên (T6.10) | `EXCEL_TESTS=1`: khoanh đúng mục SUM trong menu Math & Trig | — |

**Tiến độ GĐ6 (01/12/2026):** 6.1 spike S2 xong ([README](../../spikes/t6-10-hop-thoai-uia/README.md)): mở được cả 4 hộp thoại Format Cells, Sort, Page Setup, Insert Chart bằng nút trên Ribbon (UIA Invoke), lớp `bosa_sdm_XL9` hoặc `NUIDialog`, tiêu đề đúng tên; chọn tab, đọc tab đang chọn được. Điều khiển trong hộp thoại **không có AutomationId**, tìm theo loại UIA + tên hiển thị (tên của nhãn đứng trước), có quy tắc cho tên trùng (`within`, `nth`), tên đổi theo trạng thái (`match: prefix`) và điều khiển hiện sau thao tác (`after`). Danh mục `excel_core/data/dialogs.json` (4 hộp thoại, 12 tab, 136 điều khiển, nhãn tiếng Việt), đọc qua `excel_core.dialog_catalog`; **kiểm trên Excel thật 136/136 điều khiển tìm thấy**, trung vị 132 ms. Phát hiện: Page Setup thuộc một cửa sổ `XLMAIN` khác của cùng tiến trình nên 6.2 phải tìm hộp thoại theo PID thay cho chủ sở hữu gốc; khi tìm không đi vào danh sách (tab Font có ~1.500 tên phông, duyệt cả cây mất 6,9 s). Chưa thử Excel giao diện tiếng Việt (`feature/T6.10-spike-hop-thoai-uia`). 6.2 lược đồ v1 thêm `guide: dialog` (`dialog`, `tab`, `control` theo mã danh mục; tầng 2 báo mã lạ, điều khiển khác tab, thiếu cả tab lẫn điều khiển). Desktop dẫn trong hộp thoại: chưa mở hoặc vừa đóng thì chỉ về nút mở (thao tác `click` trước đó, không có thì nút mở trong danh mục); đang mở thì khoanh tab cần mở, mục phải chọn trước hoặc chính điều khiển, xong thì sang thao tác kế (mục đã chọn, ô đã đánh dấu, ô nhập/nút đã bấm vào); tìm hộp thoại theo tiến trình nên Page Setup cũng thấy; dòng danh sách của hộp thoại kiểu cũ đọc mục đang chọn từ danh sách cha. Ví dụ `examples/b09-dinh-dang-hop-thoai.json` (Format Cells → Number → Currency) tự kiểm đạt; `EXCEL_TESTS=1` trên Excel thật: Currency → Decimal places → OK, đổi tab thì chỉ lại tab Number, Cancel thì quay về nút mở; Page Setup, Sort, Insert Chart đều tìm thấy (`feature/T6.10-dan-hop-thoai`). 6.3 tài liệu soạn thêm khối **Trong hộp thoại** (`dialog`: hộp thoại, tab, điều khiển theo danh mục; biên dịch thành `guide: dialog`, mã sai hoặc điều khiển khác tab → `control_invalid`, lời dẫn mặc định theo tên Excel hiện); dịch ngược ra khối sửa được; 2 ca conformance biên dịch, 6 ca tầng 2 dùng chung. Web: biểu mẫu chọn hộp thoại, tab, điều khiển (lọc theo tab, ghi điều khiển hiện sau thao tác nào), xem trước lời dẫn; luật tầng 2 như excel_core; danh mục đọc qua `@excel-data` (theo D5 chưa cần `/catalog/dialogs`). Ví dụ `examples/dinh-dang-hop-thoai.json`: bước định dạng số dẫn qua Format Cells → Number → Currency → OK, tự kiểm đạt trên bộ file b09 (`feature/T6.10-khoi-hop-thoai`). 6.4 mục con trong menu thư viện hàm (Math & Trig → SUM…) và menu chuột phải của ô: **chế độ ghi nhận của giảng viên** `python -m tutor_desktop.ribbon_probe --record <nút mở menu>` đọc các mục đang hiện qua UIA và gộp vào `ribbon_catalog.json` (`menu_item` + `parent` + `uia_names`, một lần kiểm trong `verified`, ghi giữ định dạng file); ghi nhận trên Excel thật 204 mục của 5 menu thư viện hàm và 19 mục menu chuột phải (`CellMenu_FormatCells`…). Desktop tìm mục dưới nút đang mở như các menu đã có, menu chuột phải là loại `context_menu` (popup `Context Menu` dưới cửa sổ XLMAIN); Web hiện các mục mới trong bộ chọn Ribbon (Formulas › Function Library › Math & Trig › SUM; Menu chuột phải › Ô). `EXCEL_TESTS=1`: khoanh danh sách để cuộn khi SUM khuất, cuộn tới thì khoanh đúng mục SUM, đóng menu thì về nút Math & Trig; khoanh đúng Format Cells... trong menu chuột phải (`feature/T6.10-muc-menu-con`). **GĐ6 xong.**

### Giai đoạn 7 — Phần toàn bài (T6.9, ≈ 5 ngày)

| Bước | Việc | Kiểm thử ngay | Xong khi |
|---|---|---|---|
| **7.1** | **Nguồn trích dẫn**: tìm đoạn giáo trình qua `/textbooks/search`, thêm thành `references`, gắn vào bước hoặc cấp gợi ý; đổi/xóa nguồn thì cập nhật nơi dùng | Ca conformance (xóa nguồn đang dùng → lỗi trỏ đúng chỗ); Vitest; chạy được khi chưa lập chỉ mục (nhập tay) | — |
| **7.2** | **Điều kiện toàn bài** (`data_unchanged`, `is_formula` toàn bài) | Tự kiểm: đạt trên cả đề và đáp án; bài làm xóa cột dữ liệu gốc → trượt | — |
| **7.3** | **Màn hình hoàn thành**, **tóm tắt bài**, **kỹ năng** theo bài và theo bước (danh sách lấy từ ma trận T1.3) | Vitest + ca conformance | Mọi trường v1 soạn được bằng biểu mẫu (bảng đối chiếu ở mục 6 của kế hoạch cũ) |
| **7.4** | Test CI **độ phủ biểu mẫu**: liệt kê mọi trường và loại trong lược đồ v1, so với danh sách trường biểu mẫu khai báo; thiếu thì CI đỏ | Chính test này | Thêm loại mới vào lược đồ mà quên biểu mẫu thì CI báo |

**Tiến độ GĐ7 (02/12/2026):** 7.1 nguồn trích dẫn: phần **Nguồn trích dẫn** của bài trên trang soạn tìm đoạn giáo trình qua `/textbooks/search` và thêm thành nguồn (tên giáo trình, tiêu đề + trang, đoạn trích, giữ `textbook_chunk_id` trên trình soạn), hoặc **nhập tay** khi giáo trình chưa lập chỉ mục; gắn nguồn vào bước và từng cấp gợi ý (phần Gợi ý 4 cấp). Nguồn dùng theo mã nên sửa tên, đoạn trích thì mọi nơi dùng thấy ngay; xóa nguồn đang dùng thì hỏi lại kèm danh sách nơi dùng và gỡ khỏi mọi bước, cấp gợi ý. Tầng 2 (`excel_core`) báo nguồn không còn tại đúng chỗ dùng (`…/reference_ids/<i>`, kể cả trong gợi ý) như Web; 4 ca conformance (`nguon-gan-buoc-va-goi-y`, `nguon-da-xoa-van-dung-o-buoc`, `nguon-da-xoa-van-dung-o-goi-y`, `nguon-nhap-tay-thieu-ten`) (`feature/T6.9-nguon-trich-dan`). 7.2 điều kiện toàn bài: phần **Điều kiện toàn bài** trên trang soạn thêm, sửa, xóa “Dữ liệu gốc không bị sửa” (`data_unchanged`) và “Giữ công thức có sẵn” (`is_formula`) theo vùng, trang tính, ghi chú cho người duyệt; đề xuất giữ dữ liệu từ vùng nguồn của các bước (bỏ vùng đã được giữ và vùng chồng lên ô học viên phải làm). Bộ biên dịch kiểm từng điều kiện (thiếu vùng, vùng sai, loại không dùng được cho toàn bài) và báo đúng ô, chuẩn hóa vùng; 4 ca conformance `toan-bai-*`. Tự kiểm trên b09: hai điều kiện soạn trên biểu mẫu đạt trên cả đề và đáp án, bài làm xóa cột D của bảng số liệu thì cả hai trượt (`feature/T6.9-dieu-kien-toan-bai`). 7.3 phần **Tổng quan bài** (tên, tóm tắt cho học viên, kỹ năng theo ma trận T1.3, ghi chú cho người duyệt `meta.notes`; trang tính mặc định hiện chỉ đọc vì trang của từng bước theo nhóm trang tính), **Kỹ năng của bước** (ghi đè kỹ năng của bài, để trống là dùng của bài) và **Màn hình hoàn thành** (lời chúc, tiêu chí chọn bước theo tên). Bộ biên dịch bỏ trường trống, báo tiêu chí thiếu nội dung, thiếu bước; tầng 2 báo bước không còn tại đúng `…/step_ids/<i>`; danh sách kỹ năng trên Web đối chiếu với enum của lược đồ v1; 4 ca conformance `hoan-thanh-*` (`feature/T6.9-hoan-thanh-ky-nang`). 7.4 test CI **độ phủ biểu mẫu** (`apps/web/src/features/script-editor/formCoverage.test.ts`): liệt kê mọi trường và loại của lược đồ v1 (`schemaFields`, 184 đường dẫn kể cả 4 cấp gợi ý và từng loại thao tác), đối chiếu với bảng khai báo `formCoverage.ts` (soạn ở phần/khối nào, hoặc hệ thống sinh); tham số của 26 loại điều kiện đối chiếu thẳng với danh mục tiêu chí, loại điều kiện toàn bài với biểu mẫu toàn bài, các giá trị liệt kê (kỹ năng, loại nguồn, thao tác cấu trúc, trục chọn, số cấp gợi ý) với lựa chọn trên biểu mẫu. Thiếu hoặc thừa thì CI đỏ; test tự kiểm thêm trường, loại thao tác, loại điều kiện giả vào bản sao lược đồ và thấy bị bắt (`feature/T6.9-do-phu-bieu-mau`). **GĐ7 xong.**

### Giai đoạn 8 — Kiểm tra trước khi phát hành (T6.9, T6.12, ≈ 6 ngày)

| Bước | Việc | Kiểm thử ngay | Xong khi |
|---|---|---|---|
| **8.1** | Nút **"Kiểm trên đề và đáp án"** gọi `/script-draft/self-check`: không chặn lưu, kết quả Đạt / Chưa đạt / Cần kiểm trên Excel / Không đủ dữ liệu, gắn vào khối | Test API trên fixtures 0.3 (đúng/sai); Vitest hiển thị theo khối | — |
| **8.2** | **Chấm thử file bài làm** ngay trên trang soạn (dùng `POST /scripts/{version_id}/try-out` hiện có) | Fixtures bài làm sai: báo đúng mã lỗi và ô | — |
| **8.3** | Bảng `script_preview_runs` + API; Desktop gửi kết quả sau mỗi lần chạy thử; Web hiện khối nào đã được kiểm trên Excel | Test Backend; test Desktop với client giả; Vitest | — |
| **8.4** | Điều kiện **gửi duyệt**: qua tầng 1–2; tầng 3 đạt hoặc có ghi chú miễn trừ; bước chỉ kiểm được trên Desktop phải có lần chạy thử đạt ở đúng phiên bản | Test API cho từng điều kiện chặn | Người duyệt thấy đủ bằng chứng trên một màn hình |

**Tiến độ GĐ8 (02–03/12/2026):** 8.1 nút **“Kiểm trên đề và đáp án”** trên trang soạn: lưu ngay rồi gọi `POST /exercises/{id}/script-draft/self-check` (đúng lần lưu `edit_token`; chỉ đọc, không tạo phiên bản, không chặn lưu). `excel_core.authoring.draft_self_check` biên dịch bản đang soạn, chạy tầng 3 và gắn mỗi điều kiện vào vị trí trong tài liệu soạn nhờ bảng nguồn của bộ biên dịch (`CompileResult.sources`): Đạt / Chưa đạt / Cần kiểm trên Excel / Không đủ dữ liệu; nhận xét (bước đạt sẵn trên đề, Red Flag, độ phủ diff, chữ gợi ý) gắn vào bước hoặc cả bài; bản còn lỗi biên dịch thì trả lỗi, chưa kiểm. Web hiện phần kết quả (đếm theo trạng thái, nhận xét, điều kiện cần xem lại kèm nút mở đúng khối), nhãn tự kiểm trên thẻ khối, kết quả trên từng điều kiện toàn bài, nhắc kiểm lại khi đã sửa sau lần kiểm. Test trên bộ dữ liệu thử 0.3: bản đúng đạt hết ở cả 8 nhóm, đổi file đáp án thành bài làm sai thì đúng tiêu chí trượt với đúng mã lỗi; API: bản đúng, bản chọn nhầm hàm, bản còn lỗi, mã lần lưu cũ (`feature/T6.9-tu-kiem-ban-soan`). 8.2 phần **Chấm thử file bài làm** trên trang soạn: chọn file đã làm thử bằng Excel, trang lưu ngay rồi gọi `POST /exercises/{id}/script-draft/try-out` (cùng hàm chấm của `/scripts/{id}/try-out`, theo bản đang soạn, không cần lưu phiên bản; `CheckGrade` thêm `path`, `block_id`). Hiện bước học viên đang làm, điều kiện chưa đạt với mã lỗi và mô tả, các ô sai, phản hồi gia sư sẽ nói, nút mở đúng khối. Test trên mọi bài làm sai của bộ dữ liệu thử 0.3: đúng mã lỗi, ô sai nằm trong vùng của điều kiện (bài gõ tay cột Thành tiền báo đúng F4:F9), đúng khối (`feature/T6.9-cham-thu-ban-soan`). 8.3 bảng `script_preview_runs` (migration `0004`) và `POST/GET /scripts/{id}/preview-runs`: Desktop ghi kết quả mỗi lần chạy thử khi đóng cửa sổ gia sư (`agent/preview_record.py`: điều kiện đạt trên Excel ít nhất một lần tính là đã kiểm, bước đã qua, bản Excel, ngôn ngữ giao diện đọc qua COM); Backend kiểm khớp phiên bản và gắn mỗi điều kiện vào khối khi đọc. Trang phiên bản trên Web có phần **Chạy thử trên Excel** (số điều kiện đã đạt trên Excel, từng lần chạy) và nhãn “Trên Excel: …” trên thẻ khối. Test Backend, Desktop (phiên thật trên b22, cửa sổ gia sư với client giả: gửi một lần khi đóng, chưa chấm thì không gửi, mất mạng không chặn đóng), Vitest (`feature/T6.9-ket-qua-chay-thu`). 8.4 **điều kiện gửi duyệt** (`services/submission_service.py`, `GET /scripts/{id}/submission-check`, `POST /scripts/{id}/submit` nhận ghi chú miễn trừ): qua tầng 1–2; tầng 3 chạy lại trên file đề và đáp án khi gửi, chỗ chưa đạt (điều kiện không đạt, không chấm được trên file mà chưa đạt khi chạy thử, lỗi bước đạt sẵn/Red Flag/quy trình) phải có ghi chú miễn trừ; điều kiện chỉ chấm được trên Desktop phải đạt ở một lần chạy thử đúng phiên bản, không miễn trừ được. Ghi chú lưu ở `self_check_report.submission` (bị từ chối thì dùng lại, chạy lại tự kiểm không mất). Web: nút **Gửi duyệt** luôn mở hộp thoại kiểm điều kiện (chỗ cần chạy thử, ô ghi chú miễn trừ, bước chỉ dựa vào Đã xong, nút mở bước); trang phiên bản đã gửi có phần **Bằng chứng gửi duyệt** (tầng 1–2, số điều kiện đạt trên file, điều kiện chỉ chấm trên Excel đã đạt, ghi chú miễn trừ kèm vị trí, nhận xét tầng 3) cùng màn hình với sơ đồ, các lần chạy thử và nút Duyệt/Từ chối. Test API cho từng điều kiện chặn, Vitest (`feature/T6.9-dieu-kien-gui-duyet`). **GĐ8 xong** (PR #53–#56).

### Giai đoạn 9 — Mẫu, sao chép, nhập/xuất (T6.11, ≈ 6 ngày)

| Bước | Việc | Kiểm thử ngay | Xong khi |
|---|---|---|---|
| **9.1** | Bảng `script_templates`; tạo mẫu từ bước/kịch bản; áp dụng mẫu tạo bản sao vào bản đang soạn | Test API + Vitest; áp dụng mẫu không đổi mẫu gốc | — |
| **9.2** | Sao chép phiên bản sang bài khác; nhập/xuất tài liệu soạn (JSON). Dùng `script-transfer-preview` có sẵn để rà trang tính/vùng lệch, sửa từng chỗ trước khi áp dụng | Fixture: kịch bản của bài A nhập vào bài B lệch trang tính → báo đúng chỗ | — |
| **9.3** | Gợi ý bước từ diff đề/đáp án (dùng `/script-suggestions` có sẵn) thành khối | Test trên fixtures 0.3 | Tạo được bài từ mẫu và từ diff khi không có LLM |

**Tiến độ GĐ9 (03/12/2026):** 9.1 bảng `script_templates` (migration `0005`: loại `steps`/`script`, tên, mô tả, kỹ năng, tài liệu soạn, số bước, người tạo, lưu trữ) và `GET/POST /script-templates`, `GET/PATCH /script-templates/{id}` (giảng viên nào cũng thấy và dùng được; người tạo hoặc quản trị viên mới sửa, lưu trữ; chỉ kiểm cấu trúc authoring và kích thước, không biên dịch). Trang soạn có **Lưu thành mẫu** (bước đang chọn kèm nguồn bước dùng, hoặc cả bài) và **Dùng mẫu** (tìm theo tên, mô tả, lọc loại; mẫu bước chèn bản sao vào cuối nhóm trang tính đang chọn với mã bước, khối, điều kiện mới, chuyển ô sang trang tính của nhóm, gộp nguồn trùng; mẫu cả bài thay bản đang soạn sau khi hỏi lại, tên và trang tính mặc định theo bài). Hàm `copyStep` dùng chung với Nhân bản bước. Test API (tạo, tìm, lọc, sai cấu trúc báo đúng đường dẫn, quyền sửa, lưu trữ, áp dụng vào bản đang soạn không đổi mẫu), Vitest logic và trang soạn (`feature/T6.11-mau-kich-ban`). 9.2 `POST /exercises/{id}/authoring-transfer-preview` rà tài liệu soạn authoring/1 của bài khác trên file đề, đáp án của bài này (không lưu): đổi trang tính theo `sheet_map`, sửa từng địa chỉ theo `range_map` (khóa là vị trí trong tài liệu), báo từng chỗ lệch tại đúng trường kèm kết quả biên dịch. Trang phiên bản có **Sao chép sang bài khác** và **Xuất JSON**; trang soạn có **Nhập JSON**, **Xuất JSON** và hộp thoại rà (chọn trang tính đích, sửa địa chỉ tại chỗ, “Kiểm lại”, hết lỗi mới áp dụng). Kế hoạch ghi dùng `script-transfer-preview` có sẵn, nhưng API đó nhận kịch bản chạy v1; bước này thêm API cùng ý cho tài liệu soạn, giữ API cũ. Test API trên fixture b22 → b09 (lệch trang tính báo đúng 5 loại vị trí, đổi trang tính rồi sửa địa chỉ thì hết lệch, lỗi biên dịch, đầu vào sai, quyền), Vitest logic, nhập JSON lệch trang tính, sao chép phiên bản, xuất JSON (`feature/T6.11-sao-chep-nhap-xuat`). 9.3 `excel_core.authoring.suggest` dựng bước authoring/1 từ diff đề/đáp án theo loại việc (nhập dữ liệu, công thức mỗi vùng một bước có Nhập công thức và Sao chép công thức, sắp xếp nhận ra khi các dòng chỉ đổi chỗ, định dạng, dòng/cột, lọc, biểu đồ, trang in, thêm trang tính), điều kiện lấy từ `suggest_checks` (bổ sung `header_footer` cho trang in); chèn/xóa dòng cột và thay đổi không suy ra được điều kiện được báo kèm lý do. API `GET /exercises/{id}/step-suggestions`; trang soạn có nút **Gợi ý từ đề/đáp án** (chọn bước, chèn bản sao vào nhóm trang tính của từng bước). Kế hoạch ghi dùng `/script-suggestions`; API đó trả từng thay đổi kèm điều kiện v1 theo trang (50 thay đổi) cho “Lấy từ đáp án”, nên bước này thêm API trả bước hoàn chỉnh và dùng chung hàm `suggest_checks`. Test trên bộ dữ liệu thử 0.3: 7 nhóm có thay đổi đều biên dịch không lỗi, mọi điều kiện đạt trên đáp án, không bước nào đạt sẵn trên đề, bài làm đúng qua hết, cả 20 bài làm sai đều trượt ít nhất một điều kiện; nhóm quan sát không có gợi ý; chèn dòng báo bỏ qua. Test API tạo bài công thức từ gợi ý tới lúc lưu thành phiên bản (tự kiểm đạt hết), Vitest logic chèn và trang soạn (`feature/T6.11-goi-y-tu-diff`). **GĐ9 xong**: tạo được bài từ mẫu (9.1) và từ diff (9.3) mà không cần LLM.

### Giai đoạn 10 — Nghiệm thu (T8.6, ≈ 5 ngày)

| Bước | Việc | Kiểm thử ngay | Xong khi |
|---|---|---|---|
| **10.1** | Soạn bằng giao diện một bài cho mỗi nhóm trong [ma trận nghiệm thu](ke-hoach-soan-bai-thu-cong.md#7-ma-trận-nghiệm-thu) (8 nhóm), với LLM tắt | Mỗi bài: tự kiểm đạt, bài làm đúng đạt, bài làm sai trượt đúng mã lỗi, chạy thử Desktop đạt | 8/8 nhóm có bằng chứng |
| **10.2** | Tình huống khó: mở lại ở trình duyệt khác, mất mạng lúc lưu, hai tab cùng sửa, người không có quyền gọi API, nhập kịch bản của workbook khác | Bộ Playwright + pytest API | Không mất dữ liệu ở mọi tình huống |
| **10.3** | Đo: số lần gọi LLM của luồng thủ công = 0; thời gian soạn một bài so với trước khi làm lại | Đếm cuộc gọi qua nhà cung cấp giả | Có số liệu cho báo cáo mục 5.2 |

**Tiến độ GĐ10 (04/12/2026):** 10.1 spec Playwright `apps/web/e2e/nghiem-thu.e2e.ts` soạn bằng giao diện một bài cho mỗi nhóm của ma trận trên bộ dữ liệu thử 0.3:

- Các bước soạn: tạo bài qua biểu mẫu; dùng **Gợi ý từ đề/đáp án**; nhóm công thức thêm mức 3 bằng **Lấy từ đáp án**; nhóm quan sát soạn tay bước Đã xong, câu hỏi và điều kiện toàn bài giữ dữ liệu gốc.
- Kết quả trên Web: **Kiểm trên đề và đáp án** không còn điều kiện chưa đạt. **Chấm thử file bài làm**: 8 bài làm đúng đạt, 22 bài làm sai trượt đúng mã lỗi. Bài được lưu thành bản.
- Desktop: chạy thử 8 bản trên Excel thật, học viên giả lập qua COM, có làm sai rồi sửa. Cả 8 bài hoàn thành.
- Hai chỗ đã sửa: bước công thức gợi ý từ diff có phản hồi theo mã lỗi (gõ cứng, cộng từng ô, sai hàm, sao chép lệch), để Desktop nêu được lỗi cách làm; cảnh báo điều kiện toàn bài không có mô tả hiện mô tả tiếng Việt của mã lỗi thay vì tên loại.
- Bằng chứng: `docs/task/t8-6-nghiem-thu-soan-thu-cong.md` (`feature/T8.6-nghiem-thu-8-nhom`).

10.2 đủ 5 tình huống, không mất dữ liệu:

- Mở lại ở trình duyệt khác, hai tab cùng sửa: Playwright `soan-thu-cong.e2e.ts` có sẵn.
- Mất mạng lúc lưu: Playwright `tinh-huong-kho.e2e.ts` mới. Báo đang thử lại, hỏi khi rời trang, nối mạng thì tự lưu đủ, trình duyệt khác thấy đủ.
- Nhập kịch bản của workbook khác: Playwright `tinh-huong-kho.e2e.ts` mới. Báo lệch và khóa áp dụng, Hủy giữ nguyên, đổi trang tính rồi áp dụng, hoàn tác được.
- Người không có quyền: pytest `test_role_matrix.py` gọi thật cả 65 thao tác của `openapi.yaml`. Không đăng nhập thì 401, học viên gọi 54 API của giảng viên/quản trị thì 403.
- Nhánh `feature/T8.6-tinh-huong-kho`.

10.3 có số liệu cho báo cáo mục 5.2:

- Số lần gọi LLM bằng 0. Pytest `test_no_llm.py` chạy cả luồng soạn qua API thật khi mọi kết nối ra ngoài bị chặn ở mức socket. Pytest cũng kiểm repo không khai báo, không import thư viện LLM.
- `scripts/measure_manual_authoring.py` đo theo chỉ số của T5.8 trên b09, b22, b14, b16. Bản nháp dựng trong 22–38 ms, AI cũ cần 8,6 s và ~10.000 token. Hợp lệ 4/4, độ phủ diff 100%.
- So với kịch bản tay: b22 bước đúng 67%, điều kiện trùng 100%; b09 50% và 62%, do gợi ý chia bước theo loại việc.
- Thao tác giảng viên: 11 với bài dùng gợi ý, 23 với công thức mức 3, 32 với bài soạn tay. Thời gian người thật soạn cần giảng viên bấm giờ.
- Nhánh `feature/T8.6-do-luong-thu-cong`.

**Nghiệm thu trên bài thật THVP02 (04/12/2026):** dùng 23 cặp file đề/lời giải của trung tâm (không lên repo).

- Rà 23 bài: 20 bài ra bước gợi ý, biên dịch được, tự kiểm đạt ngay. Bài 05, 06 (chèn/xóa dòng cột) và 12 (in PDF) soạn tay.
- Chạy đầu cuối 8 bài (07, 10, 13, 14, 15, 16, 22, 26) phủ 7 nhóm của ma trận. Web: tự kiểm đạt, chấm thử lời giải hoàn thành, chấm thử đề dừng ở bước đầu. Desktop với Excel thật: học viên giả lập đi hết bài, kể cả bước in PDF.
- 9 chỗ sửa ở `excel_core`, mỗi chỗ có test:
  - chiều cao dòng lệch ≤ 2 pt là nhiễu;
  - gợi ý nội dung học viên dựng trên trang mới;
  - bước thêm trang tính đứng đầu và gom đúng nhóm;
  - vùng đọc bỏ ô trống mang định dạng phủ cả trang, kèm mở file một lần (Bài 15, 26 từ 8–16 s xuống 3,2 s đo trực tiếp, 6–8 s qua API);
  - ô bị gộp không sinh điều kiện phông, căn lề, giá trị;
  - điều kiện viền bỏ cạnh trong vùng gộp;
  - ngưỡng màu theme ±5 (đo 929 màu);
  - trang in chỉ kiểm phần khác đề;
  - số seri đổi sang ngày là đổi định dạng.
- Bằng chứng: `docs/task/t8-6-nghiem-thu-bai-that.md` (`feature/T8.6-nghiem-thu-bai-that`).

**Mỗi bài Excel một bài soạn (04/12/2026, quyết định Q4):**

- Giới hạn nâng từ 30 lên 60 bước mỗi bài, ở lược đồ v1, `authoring/1`, gợi ý từ diff và Web.
- Bài 14 soạn trọn trong một bài: 35 bước, 245 điều kiện; mở file lời giải trên Desktop đi hết 35/35.
- Desktop mỗi lượt chấm chỉ đọc lại 8 điều kiện của bước đã xong, xoay vòng. Đọc COM ở cuối bài dài từ 20 s xuống 0,2–6 s.
- Phông của ô trống không thành điều kiện (Excel lấy phông theo dòng/cột, openpyxl đọc phông mặc định).
- Nhánh `feature/T8.6-mot-bai-mot-giao-dien`.

## 5. Thứ tự, phụ thuộc và lịch dự kiến

```
GĐ0 ─▶ GĐ1 ─▶ GĐ2 ─┬─▶ GĐ3 ─────────────┐
                    ├─▶ GĐ4               ├─▶ GĐ8 ─▶ GĐ9 ─▶ GĐ10
                    ├─▶ GĐ5 (sau spike S1)│
                    └─▶ GĐ7               │
            spike S2 ─▶ GĐ6 ──────────────┘
```

- GĐ0–GĐ2 làm tuần tự vì mọi phần sau dựa trên mô hình tài liệu soạn và lưu trữ thật.
- Sau GĐ2, bốn hướng GĐ3, GĐ4, GĐ5, GĐ7 làm song song được nếu chia người (mỗi hướng chạm khối riêng). Hai spike S1, S2 nên làm sớm, song song với GĐ1, để có kết quả trước khi tới GĐ5 và GĐ6.
- Tổng ước lượng ≈ 82 ngày công. Với 3 người làm song song từ 01/12/2026: GĐ0–GĐ2 xong khoảng 22/12; GĐ3–GĐ7 xong khoảng 16/01/2027; GĐ8–GĐ10 xong khoảng đầu tháng 02/2027, sát Tết Nguyên đán. Mốc này **trễ hơn** GĐ8 của kế hoạch chung (bắt đầu 18/01). Nếu cần giữ mốc, đề xuất hạ GĐ6 (hộp thoại), 5.8 (hàm lồng) và GĐ9 (mẫu, nhập/xuất) xuống sau thực nghiệm, khi đó xong khoảng 26/01.

## 6. Rủi ro

| Rủi ro | Cách giảm |
|---|---|
| UI Automation không đọc được thanh công thức lúc đang gõ, hoặc mã điều khiển hộp thoại khác nhau giữa bản Excel | Spike S1, S2 có giới hạn thời gian; phương án dự phòng là chấm sau Enter và dẫn bằng chữ |
| Chuyển đổi bản nháp cũ làm mất dữ liệu | `decompile` có khối `raw`; test khứ hồi trên mọi kịch bản hiện có trước khi chạy migration |
| Lưu dở gọi biên dịch ở máy chủ mỗi 800 ms gây chậm | Đo thời gian biên dịch trong 1.2 (mục tiêu < 50 ms cho 30 bước); chỉ chạy tầng 1–2, tầng 3 chỉ khi bấm nút |
| Desktop cũ gặp loại thao tác hoặc điều kiện mới | Bước 0.2 làm trước; Desktop báo "chưa hỗ trợ" và bỏ qua |
| Lịch trễ so với thực nghiệm | Ưu tiên GĐ0–GĐ5 và GĐ8; hạ GĐ6, 5.8, GĐ9 nếu cần |
