# T5.5 — AI viết lời cho quy trình gợi ý

**Trạng thái:** 🔄 Phần AI viết lời xong (04/12/2026, `feature/T5.5-ai-viet-loi-quy-trinh`). Từ 24/12/2026 AI đọc đề, chia bước và tự kiểm (mục 5). Còn mở: đánh giá T5.8 trên quy trình mới.

## 1. Cách làm

Làm theo quyết định A8 trong [kien-truc.md](../thiet-ke/kien-truc.md): **AI chỉ viết lời, khung do phần tất định dựng.**

1. Phần gợi ý bước có sẵn (`excel_core.authoring.suggest`, `GET /exercises/{id}/step-suggestions`) dựng khung từ diff đề/đáp án và không gọi LLM. Khung gồm các bước, vùng, khối thao tác và điều kiện kiểm chứng. Các điều kiện này đã thử đạt trên đáp án và chưa đạt trên đề.
2. `POST /exercises/{id}/step-suggestions/ai` gửi khung đó cho AI. AI chỉ viết bốn trường: **tên bước**, **yêu cầu bước**, **gợi ý cấp 1** và **gợi ý cấp 2**. Khối thao tác, vùng và điều kiện giữ nguyên, nên AI không bịa được nội dung chấm.
3. Lời AI viết được kiểm tra từng trường trước khi dùng. Trường không đạt thì giữ lời gợi ý gốc và ghi chú lý do cho giảng viên:
   - đủ trường và không trống;
   - không quá dài: tên bước tối đa 120 ký tự, các trường khác tối đa 600;
   - chỉ nhắc tới ô nằm trong vùng của bước, trừ khổ giấy đứng sau "giấy" hoặc "khổ", ví dụ "giấy A4". Đây là cách chặn lỗi bịa địa chỉ đã gặp ở T2.6.
4. Bài dài được chia thành nhiều lần gọi, mỗi lần 15 bước. Mỗi lần gọi đều kèm dàn ý cả bài, với tên bước đã viết ở các lần trước, để lời các phần liền mạch và không trùng tên.
5. Nếu AI trả lời hỏng (không phải JSON, rỗng hoặc bị cắt), hệ thống gọi lại một lần. Lỗi kết nối, khóa API hay giới hạn lượt thì trả `502 ai_failed`.
6. Bước công thức (05/12/2026, cùng T7.7). Desktop tự dẫn học viên từng phím: gõ `=SUM(`, bôi vùng, gõ dấu phân cách, đóng ngoặc, Enter. AI được giao như sau:
   - **Dữ liệu AI nhận** (`cong_thuc`):
     - mẫu công thức;
     - đúng các bước gõ mà Desktop sẽ hiện, cùng cách tách `excel_core.formula_steps`;
     - mô tả hàm và từng tham số trong danh mục hàm;
     - các tham số cần giải thích. Tham số cùng dòng có sẵn tên cột do phần gợi ý lấy từ tiêu đề, ví dụ `C4` → "cột Chức vụ".
   - **Yêu cầu bước:** nói cần tính gì và bằng hàm nào, không liệt kê phím gõ.
   - **Gợi ý cấp 2:** nêu vai trò từng tham số theo thứ tự gõ.
   - **Trường mới `arguments`:** ý nghĩa từng tham số trong bảng, ví dụ `$H$4:$I$6` → "bảng phụ cấp theo chức vụ". Lời này được ghi vào `argument_notes` của khối công thức. Desktop ghép nó vào bước nhỏ gõ tham số đó: "Bấm vào ô C4 — chức vụ cần tra".
   - **Kiểm tra trước khi dùng:** tham số phải có trong công thức (viết khác `$` hay hoa thường vẫn khớp). Lời không trống, tối đa 100 ký tự, và chỉ nhắc tới ô của bước.

Web (05/12/2026):

- **Nút Soạn bằng AI** nằm cạnh "Soạn thủ công" ở trang bài, chỉ hiện khi `GET /ai/status` báo AI đang bật.
- **Bấm nút** thì mở trình soạn (sơ đồ kịch bản) và gọi AI ngay. Khung trên sơ đồ báo "AI đang soạn…". Xong thì báo mô hình, số bước, thời gian và các chỗ giữ lời gợi ý.
- **Bản đang soạn trống:** các bước được đưa thẳng vào sơ đồ để sửa tiếp như soạn thủ công.
- **Bản đang soạn đã có bước:** hỏi trước khi thêm vào cuối nhóm trang tính.
- **Tải lại trang:** không gọi AI lại.
- **AI lỗi:** báo lỗi và có nút "Thử lại".
- **Hộp thoại "Gợi ý bước từ đề và đáp án":** giữ như cũ, không dùng AI.

## 2. Cấu hình

Backend gọi API tương thích OpenAI (`/chat/completions`) bằng `httpx`, không dùng SDK. Cách gọi:

- đầu tiên dùng `response_format: json_schema`;
- nếu nhà cung cấp từ chối thì lùi về `json_object`.

**Trang Cài đặt AI** trên Web (24/12/2026, chỉ quản trị viên): nhập khóa API, địa chỉ, mô hình, giới hạn token mỗi tháng, bật hoặc tắt.

- **Khóa API** lưu mã hóa trong bảng `ai_settings`, khóa mã hóa suy ra từ `JWT_SECRET`. Không API nào trả khóa ra, nhật ký không ghi. Đổi `JWT_SECRET` thì trang báo "Cần nhập lại khóa".
- **Đổi địa chỉ** sang máy chủ khác thì phải nhập lại khóa, để khóa cũ không bị gửi nhầm nơi.
- **Thử kết nối** gửi một câu rất ngắn bằng cấu hình đã lưu và báo lý do khi lỗi.
- **Giới hạn tháng** tính cả token vào và ra, cả lần AI trả lời hỏng, theo giờ Việt Nam. Hết giới hạn thì trả `429 ai_quota_exceeded`. Chỉ kiểm ở đầu mỗi lượt soạn, nên bài đang soạn dở vẫn xong và tháng có thể vượt nhẹ.

Chưa lưu cấu hình lần nào thì Backend dùng `.env` (cho máy phát triển):

| Biến | Ý nghĩa |
|---|---|
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | Địa chỉ API, tên mô hình, khóa. Thiếu một trong ba thì AI tắt |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_TOKENS` | Mặc định 120 giây và 24.000 token (mô hình tính cả token suy luận). Luôn đọc từ `.env` |

Khi AI tắt, `/ai/status` trả `available: false` và `/step-suggestions/ai` trả `503 ai_unavailable`. Luồng soạn thủ công vẫn không kết nối ra ngoài, đã kiểm bằng `tests/integration/test_no_llm.py`.

## 3. Mã nguồn

| Phần | File |
|---|---|
| Client LLM | `apps/backend/src/tutor_backend/ai/llm_client.py` |
| Lời nhắc | `apps/backend/src/tutor_backend/ai/prompts/step_writer.md` |
| Tóm tắt bước, kiểm tra và áp lời | `apps/backend/src/tutor_backend/ai/step_writer.py` |
| Cấu hình, mã hóa khóa, đếm token | `services/ai_settings_service.py`, `core/secret_box.py`, `api/v1/ai.py`; Web `features/ai-settings/` |
| Dịch vụ, gọi lại, thống kê | `apps/backend/src/tutor_backend/services/ai_writing_service.py` |
| API | `api/v1/scripts.py`; [openapi.yaml](../thiet-ke/openapi.yaml) |
| Web | `features/script-editor/SuggestStepsDialog.tsx`, `scriptApi.ts` |
| Test | `tests/unit/test_step_writer.py`, `tests/unit/test_llm_client.py`, `tests/integration/test_ai_writing.py` dùng AI giả, không gọi mạng; `scriptEditor.test.tsx` |

Test tích hợp kiểm tra ba điều:

- mọi khối trừ yêu cầu bước giữ nguyên;
- tài liệu soạn từ lời AI vẫn biên dịch được và tự kiểm đạt;
- gọi lại khi AI trả lời hỏng.

## 4. Chạy thật

Bài 14 THVP02 (35 bước), mô hình `mercury-3`, chạy qua Backend thật.

### Lần 1 (04/12/2026): AI chỉ thấy khung bước

| Chỉ số | Kết quả |
|---|---|
| Bước AI viết được | 35/35, không trường nào bị loại |
| Số lần gọi | 2 (20 + 15 bước) |
| Thời gian | 15,6 s cả yêu cầu |
| Token | 19.809 vào, 9.197 ra |

Hai chỗ yếu:

- **Gợi ý cấp 2 ở bước công thức chung chung.** Bước chỉ kiểm "là công thức, giá trị như đáp án" thì AI không biết công thức đáp án, nên gợi ý kiểu "dùng SUM, AVERAGE hoặc phép tính đơn giản".
- **Lần gọi thứ hai gần như chép lại tên gợi ý.** Nhiều bước trùng tên, ví dụ ba bước "Định dạng ô: …".

### Lần 2 (05/12/2026): thêm thay đổi đề → đáp án và dàn ý theo tên đã viết

Đã sửa ba chỗ:

- Mỗi bước gửi kèm `thay_doi`, tối đa 10 thay đổi dạng "loại vùng: trước → sau", trong đó có công thức đáp án (bỏ chú thích R1C1). Ô nhắc tới trong thay đổi được tính là ô của bước, nên gợi ý nhắc ô tham chiếu (ví dụ B12 trong `=B12+1`) không bị loại.
- Lời nhắc yêu cầu tên bước nêu rõ đối tượng và không trùng tên khác trong dàn ý. Dàn ý của lần gọi sau dùng tên AI đã viết ở các lần trước.
- Mô hình tính cả token suy luận vào phần trả lời, khoảng 4.000 token mỗi lần gọi. Một lần thử 20 bước với giới hạn 12.000 token bị cắt, nên giảm còn 15 bước mỗi lần và nâng giới hạn lên 24.000 token.

| Chỉ số | Lần chạy A | Lần chạy B |
|---|---|---|
| Bước AI viết được | 35/35 | 35/35 |
| Số lần gọi | 3 | 3 |
| Thời gian phía AI | 26,6 s | 19,2 s |
| Token vào / ra | 25.443 / 18.583 | 25.730 / 12.828 |
| Tên bước trùng | 0 | 0 |

Ví dụ gợi ý cấp 2:

| Bước | Lần 1 | Lần 2 |
|---|---|---|
| 6 (B13:B15) | "Sử dụng các hàm tính toán phù hợp như SUM, AVERAGE, hoặc phép tính đơn giản." | "Nhập công thức lấy ô phía trên cộng thêm 1, …, rồi kéo điền xuống đến B15." |
| 29 (K10:AL10) | "Gõ công thức có chứa hàm IF vào ô K10, …" | "Dùng hàm IF kết hợp hàm WEEKDAY trên ô K11: nếu WEEKDAY trả về 1 thì hiển thị CN, …" |

Kiểm thử đầu – cuối:

- **Web:** bài mới, gợi ý bước, AI viết lời, tự kiểm 245/245 đạt, chấm thử đúng, rồi lưu bản.
- **Desktop trên Excel thật:** bài làm là file lời giải, gia sư đi hết 35/35 bước; lời AI hiện đúng ở tên bước, yêu cầu và gợi ý.

### Lần 3 (24/12/2026): trang thật, khóa nhập ở trang Cài đặt AI

Bài bảng lương nhóm tự soạn (`tests/fixtures/authoring/cong-thuc`), 3 bước VLOOKUP, SUM, IF, một lần gọi `mercury-3`.

| Chỉ số | Kết quả |
|---|---|
| Bước AI viết được | 3/3, lời khớp công thức đáp án |
| Thời gian phía AI | 7 s |
| Token | 7.367 |
| Kiểm tra trên đề và đáp án | 16/16 điều kiện đạt, phủ 100% |

Một chỗ yếu: cả 3 lời yêu cầu ghi địa chỉ ô (E4, E5:E9), trái quy ước vì gia sư đã khoanh sẵn. Lời nhắc giờ dặn gọi theo tên cột. Soạn lại cùng bài (8 s, 6.020 token): cả 3 bước không còn địa chỉ ô, ví dụ "nhập công thức VLOOKUP vào ô đầu tiên của cột Phụ cấp".

Còn lại:

- Gợi ý cấp 2 đôi khi gần lộ đáp án, ví dụ "B13 = B12 + 1". Giảng viên đọc lại trước khi lưu.
- Thời gian dao động 18–46 s mỗi bài.
- T5.8 đo trên nhiều bài.

## 5. AI đọc đề, tự kiểm và màn hình duyệt

Thêm ngày 24/12/2026 theo [kế hoạch soạn bằng AI](../quan-ly/ke-hoach-soan-bang-ai.md), giai đoạn 3 đến 5. Nguyên tắc A8 giữ nguyên: AI không viết điều kiện chấm.

**Che thông tin liên hệ.** `llm_client.mask_contacts` thay số điện thoại, số CCCD, email bằng mã tạm trước khi gửi và trả lại chữ gốc khi nhận câu trả lời. Họ tên **không** được che: nhiều bài lọc, thay thế, tách chuỗi dựa vào chính họ tên đó.

**Chạy nền.** `POST /exercises/{id}/ai-compose-jobs` tạo lượt soạn, Web hỏi lại tiến độ. Đóng trang không mất kết quả. Các khâu:

1. **Đọc đề:** gom chữ trong ô, chữ trong hình vẽ và đề dạng chữ thành các câu có mã; gom thay đổi giữa đề và lời giải thành các việc có mã.
2. **Chia bước:** AI xếp các việc vào bước theo câu đề, hoặc ghi "đề không yêu cầu" kèm lý do. Mã lạ, việc bị sót hay bị xếp hai lần thì code sửa lại hoặc trả lại.
3. **Viết lời:** như mục 1.
4. **Tự kiểm và sửa lời** (`ai/review.py`, `ai/word_check.py`, `excel_core.authoring.draft_probe`):
   - lời giải phải đạt, đề phải chưa đạt, bài cố ý làm sai phải bị bắt;
   - lời không được lộ công thức, bịa số, trùng tên bước, hay thiếu mốc của hàm điều kiện;
   - lời có lỗi được gửi AI sửa tối đa hai vòng, chỉ nhận bản sửa ít lỗi hơn. Khối thao tác và điều kiện không đổi.

**Kết quả từng bước:** `status` là `checked` khi qua hết các phép kiểm, `review` khi còn nghi ngờ (`doubts` ghi lý do). Cả bài có `lesson_doubts`, `uncovered` (câu đề chưa thành bước) và `optional` (việc AI cho là đề không yêu cầu, thêm lại được).

**Màn hình duyệt trên Web** (`AiStepReview.tsx`, `aiReview.ts`, `AiComposePanel.tsx`):

- nhãn "Đã kiểm", "Cần xem", "Đã xem" ở danh sách bước, nút Bước tiếp theo để đi lần lượt các bước cần xem;
- khung trên mỗi bước hiện câu đề và lý do cần xem;
- **Nhờ AI viết lại** một bước kèm yêu cầu của giảng viên (`POST /exercises/{id}/ai-rewrite-step`), so lời cũ với lời mới rồi mới nhận; khối và điều kiện giữ nguyên, hoàn tác được;
- nhãn duyệt lưu trên máy chủ (`PUT /ai-compose-jobs/{id}/review`), nên đổi máy hay tải lại trang vẫn còn.

**Chia bước (25/12/2026).** Phần dựng khung nhận ra tìm và thay thế (Ctrl+H), gom công thức lặp lại của bảng chia nhóm, xếp công thức theo thứ tự làm được. Dàn ý AI không dồn được các việc phải học riêng vào một bước: hai cột công thức, các thao tác PivotTable, tạo Table và đặt tên, các kiểu số khác nhau (`separate_work`). Số liệu ở [t5-8, mục 7](t5-8-danh-gia-sinh-kich-ban.md#7-đo-trên-bài-của-trung-tâm-25122026).
