# T5.5 — AI viết lời cho quy trình gợi ý

**Trạng thái:** 🔄 Phần AI viết lời xong (04/12/2026, `feature/T5.5-ai-viet-loi-quy-trinh`). Còn mở: đánh giá T5.8 trên quy trình mới, AI đọc đề để chia lại bước (T5.9).

## 1. Cách làm

Làm theo quyết định A8 trong [kien-truc.md](../thiet-ke/kien-truc.md): **AI chỉ viết lời, khung do phần tất định dựng.**

1. Phần gợi ý bước có sẵn (`excel_core.authoring.suggest`, `GET /exercises/{id}/step-suggestions`) dựng khung từ diff đề/đáp án và không gọi LLM. Khung gồm các bước, vùng, khối thao tác và điều kiện kiểm chứng. Các điều kiện này đã thử đạt trên đáp án và chưa đạt trên đề.
2. `POST /exercises/{id}/step-suggestions/ai` gửi khung đó cho AI. AI chỉ viết bốn trường: **tên bước**, **yêu cầu bước**, **gợi ý cấp 1** và **gợi ý cấp 2**. Khối thao tác, vùng và điều kiện giữ nguyên, nên AI không bịa được nội dung chấm.
3. Lời AI viết được kiểm tra từng trường trước khi dùng. Trường không đạt thì giữ lời gợi ý gốc và ghi chú lý do cho giảng viên:
   - đủ trường và không trống;
   - không quá dài: tên bước tối đa 120 ký tự, các trường khác tối đa 600;
   - chỉ nhắc tới ô nằm trong vùng của bước, trừ khổ giấy đứng sau "giấy" hoặc "khổ", ví dụ "giấy A4". Đây là cách chặn lỗi bịa địa chỉ đã gặp ở T2.6.
4. Bài dài được chia thành nhiều lần gọi, mỗi lần 20 bước. Mỗi lần gọi đều kèm dàn ý cả bài để lời các phần liền mạch.
5. Nếu AI trả lời hỏng (không phải JSON, rỗng hoặc bị cắt), hệ thống gọi lại một lần. Lỗi kết nối, khóa API hay giới hạn lượt thì trả `502 ai_failed`.

Web: hộp thoại "Gợi ý bước từ đề và đáp án" có nút **Viết lời bằng AI**. Nút chỉ hiện khi `GET /ai/status` báo máy chủ đã cấu hình AI. Kết quả hiện mô hình, số bước đã viết, thời gian và các chỗ giữ lời gợi ý. Nút **Dùng lời gợi ý gốc** quay về bản gốc. Giảng viên vẫn chọn bước và sửa như bản gợi ý thường.

## 2. Cấu hình

Backend gọi API tương thích OpenAI (`/chat/completions`) bằng `httpx`, không dùng SDK. Cách gọi:

- đầu tiên dùng `response_format: json_schema`;
- nếu nhà cung cấp từ chối thì lùi về `json_object`.

Cấu hình đặt trong `apps/backend/.env`:

| Biến | Ý nghĩa |
|---|---|
| `LLM_BASE_URL` | Địa chỉ API, ví dụ nhà cung cấp đã chốt ở [T0.4](t0-4-chon-llm.md) |
| `LLM_MODEL` | Tên mô hình |
| `LLM_API_KEY` | Khóa API, để trống thì tắt tính năng |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_TOKENS` | Mặc định 120 giây và 12.000 token |

Nếu thiếu một trong ba biến đầu, tính năng tắt: `/ai/status` trả `available: false` và `/step-suggestions/ai` trả `503 ai_unavailable`. Luồng soạn thủ công vẫn không kết nối ra ngoài, đã kiểm bằng `tests/integration/test_no_llm.py`.

## 3. Mã nguồn

| Phần | File |
|---|---|
| Client LLM | `apps/backend/src/tutor_backend/ai/llm_client.py` |
| Lời nhắc, tóm tắt bước, kiểm tra và áp lời | `apps/backend/src/tutor_backend/ai/step_writer.py` |
| Dịch vụ, gọi lại, thống kê | `apps/backend/src/tutor_backend/services/ai_writing_service.py` |
| API | `api/v1/scripts.py`; [openapi.yaml](../thiet-ke/openapi.yaml) |
| Web | `features/script-editor/SuggestStepsDialog.tsx`, `scriptApi.ts` |
| Test | `tests/unit/test_step_writer.py`, `tests/unit/test_llm_client.py`, `tests/integration/test_ai_writing.py` dùng AI giả, không gọi mạng; `scriptEditor.test.tsx` |

Test tích hợp kiểm tra ba điều:

- mọi khối trừ yêu cầu bước giữ nguyên;
- tài liệu soạn từ lời AI vẫn biên dịch được và tự kiểm đạt;
- gọi lại khi AI trả lời hỏng.

## 4. Chạy thật (04/12/2026)

Bài 14 THVP02, mô hình `mercury-3`, chạy qua Backend thật:

| Chỉ số | Kết quả |
|---|---|
| Số bước | 35 |
| Bước AI viết được | 35/35, không trường nào bị loại |
| Số lần gọi | 2 (20 + 15 bước) |
| Thời gian | 14,3 s phía AI, 15,6 s cả yêu cầu |
| Token | 19.809 vào, 9.197 ra |

Nhận xét:

- **Tên bước và yêu cầu bước:** rõ, đúng vùng và đúng tên trang tính.
- **Gợi ý cấp 1:** nêu được mục đích.
- **Gợi ý cấp 2 ở bước công thức:** còn chung chung. Bước chỉ kiểm "là công thức, giá trị như đáp án" thì AI không biết công thức đáp án, nên gợi ý kiểu "dùng SUM, PRODUCT hay phép nhân".

Hướng sửa: đưa công thức của ô đầu vùng trong đáp án vào phần tóm tắt bước. Việc này để lại cho T5.8 đo trước và sau khi sửa.
