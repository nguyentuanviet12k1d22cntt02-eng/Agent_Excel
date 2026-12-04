# T8.6 — Nghiệm thu soạn thủ công theo ma trận dạng bài (GĐ10 bước 10.1–10.3)

**Ngày:** 04/12/2026 · **Môi trường thử:** Windows 10 Pro, định dạng vùng vi-VN, Microsoft 365 Excel 16.0 build 20326 (giao diện tiếng Anh), Python 3.14, Playwright 1.65 (Microsoft Edge), Backend và Web dev của repo.
**Phạm vi:** bước 10.1 của [kế hoạch xây dựng lại](../quan-ly/ke-hoach-xay-dung-lai-soan-thu-cong.md). Ma trận ở [mục 7](../quan-ly/ke-hoach-soan-bai-thu-cong.md#7-ma-trận-nghiệm-thu), dữ liệu thử là bộ 0.3 ([`authoring_cases.json`](../../packages/excel_core/tests/fixtures/authoring_cases.json), file trong `packages/excel_core/tests/fixtures/authoring/<nhóm>/`).

## 1. Kết luận

**8/8 nhóm có bằng chứng.** Mỗi bài được soạn hoàn toàn bằng giao diện, không gọi LLM: Backend không còn mã gọi nhà cung cấp LLM nào (đã gỡ ở T5.5; `git grep` không thấy thư viện LLM trong repo). Kết quả:

- tự kiểm không có điều kiện chưa đạt;
- 8 bài làm đúng đều đạt;
- 22 bài làm sai đều trượt đúng mã lỗi mong đợi;
- chạy thử trên Desktop với Excel thật đi hết bài, mỗi nhóm có thêm ít nhất một lần làm sai.

Khi thử, phát hiện và sửa 2 chỗ còn thiếu (mục 4).

## 2. Cách làm

**Web.** Spec [`apps/web/e2e/nghiem-thu.e2e.ts`](../../apps/web/e2e/nghiem-thu.e2e.ts) chạy trong CI cùng các spec Playwright khác. Với mỗi nhóm:

1. Tạo bài qua biểu mẫu **Tạo bài tập** (tải file đề, đáp án, chọn trang tính mở đầu).
2. Mở **Soạn thủ công** và soạn:
   - 7 nhóm có chênh lệch đề/đáp án: thêm mọi bước từ **Gợi ý từ đề/đáp án**.
   - Nhóm công thức: thêm tiêu chí **Mức 3** (đúng từng tham số) bằng **Lấy từ đáp án** trong khối Kiểm chứng của bước VLOOKUP và bước SUM. Đề yêu cầu phương pháp nên phải kiểm tham số.
   - Nhóm quan sát (không có chênh lệch): soạn tay bằng **Thêm bước**, gồm:
     - bước *Học viên bấm Đã xong*;
     - bước *Câu hỏi trả lời trên Desktop* (đáp án `B6`);
     - điều kiện toàn bài *Dữ liệu gốc không bị sửa* cho `A4:B7`.
3. Bấm **Kiểm trên đề và đáp án**: không điều kiện nào ở trạng thái *Chưa đạt* hoặc *Không đủ dữ liệu*.
4. Dùng **Chấm thử file bài làm** với từng file bài làm:
   - bài làm đúng: không điều kiện nào trượt;
   - bài làm sai: mã lỗi hiện trên trang phải chứa mọi mã mong đợi.
5. **Lưu thành bản kịch bản.**

**Desktop.** Đăng nhập Desktop, mở chế độ chạy thử đúng bản đã lưu (Excel hiện cửa sổ thật). Một script giả lập học viên thao tác bằng COM trên file chạy thử, mỗi thao tác chờ 5 giây cho gia sư đọc lại và chấm, chụp màn hình và cửa sổ gia sư. Script gồm cả thao tác sai có chủ ý, rồi sửa lại. Script và 148 ảnh chụp nằm ở máy thử, không đưa vào repo.

## 3. Kết quả từng nhóm

| Nhóm | Bài soạn | Tự kiểm | Bài làm sai → mã lỗi trên Web | Chạy thử Desktop (Excel thật) |
|---|---|---|---|---|
| Địa chỉ ô và nhiều trang tính | 2 bước (gộp ô ở `Ban_hang`, nhập ở `Danh_muc`) | 2 đạt | chưa gộp → `not_merged`; nhập nhầm trang → `empty` | 2/2 bước, hoàn thành. Gõ nhầm sang trang `Ban_hang` không làm bước 2 đạt |
| Nhập liệu và định dạng | 5 bước (3 bước kiểu dữ liệu qua Format Cells, nhập, phông/nền/viền) | 8 đạt | số lưu dạng chữ → `stored_as_text`; sai loại định dạng → `wrong_category`; thiếu viền → `missing_border` | 5/5, hoàn thành. Định dạng % cho cột số: *“Chọn đúng loại định dạng (Số (Number)) ở D4, D5, D6.”*; gõ `'1250`: *“Số hoặc ngày đang lưu dạng chữ (nằm bên trái ô) ở D4.”* kèm phản hồi của gia sư |
| Công thức | 3 bước (VLOOKUP, SUM, IF: nhập ô đầu rồi sao chép), thêm mức 3 cho VLOOKUP và SUM | 14 đạt | gõ cứng → `hardcoded_value`; cộng từng ô → `used_operator_instead`, `wrong_function`; thiếu `$` → `argument_not_absolute`, `wrong_value`; sai hàm tra cứu → `wrong_function`; thiếu tham số → `argument_missing`; sai vùng tra → `argument_wrong_range`; sai cột trả → `argument_wrong_value` | 3/3, hoàn thành. Gõ cứng E4: *“Ô đang chứa số gõ tay: xóa đi rồi nhập công thức (bắt đầu bằng dấu =) dùng hàm VLOOKUP.”*; `=D4+E4`: *“Đề yêu cầu dùng hàm SUM, không cộng từng ô bằng dấu +.”* |
| Cấu trúc trang tính | 1 bước (ẩn cột D, Red Flag, độ rộng cột B qua Home → Format) | 2 đạt | ẩn nhầm cột → `wrong_visibility`; sai độ rộng → `wrong_size` | 1/1, hoàn thành. Ẩn nhầm cột C rồi hiện lại không làm bước đạt. Gõ độ rộng 30 (khác hướng dẫn 29.29, lệch quá dung sai 0,5) → `wrong_size`, gõ đúng thì đạt |
| Sắp xếp và lọc | 2 bước (sắp xếp theo Lương giảm dần, lọc Phòng) | 5 đạt | sắp một cột → `rows_broken`; xóa dòng thay vì lọc → `no_filter` (kèm `rows_broken`) | 2/2, hoàn thành. Sắp riêng cột Lương → `rows_broken` (*các dòng không còn giữ nguyên như file đề*) |
| Trang in | 1 bước (hướng giấy, khổ, vừa 1 trang ngang, vùng in, số trang ở chân trang) | 2 đạt | giấy dọc → `wrong_orientation`; thiếu số trang → `missing_page_number` | 1/1, hoàn thành. Thiết lập giấy dọc → `wrong_orientation`, đổi giấy ngang thì đạt |
| Biểu đồ | 1 bước (biểu đồ cột từ `A4:B8`, có tiêu đề) | 1 đạt | biểu đồ đường → `wrong_chart_type`; thiếu tiêu đề → `missing_title` | 1/1, hoàn thành. Biểu đồ đường → `wrong_chart_type`; tiêu đề thiếu chữ so với yêu cầu → `missing_title` |
| Quan sát và tương tác | 2 bước soạn tay (quan sát Hộp Tên với Đã xong, câu hỏi `B6`), điều kiện toàn bài giữ `A4:B7` | 1 đạt, 2 cần kiểm trên Excel | sửa dữ liệu, xóa ô → `source_modified` | 2/2, hoàn thành. Sửa B5: *“⚠ Gia sư nhắc ngay: Dữ liệu gốc của đề bị sửa ở B5. Bấm Ctrl+Z để hoàn tác.”*, trả lại thì hết cảnh báo. Trả lời `B5`: *“Chọn ô số 25 rồi nhìn Hộp Tên bên trái.”*; sửa thành `B6`: *“Đúng, cột B dòng 6.”*, rồi Tiếp tục |

Mã lỗi thừa trên Web (ví dụ `wrong_value` cùng `argument_missing`) là điều kiện khác của cùng bước cũng trượt, đúng với bài làm đó. Hai điều kiện *Cần kiểm trên Excel* của nhóm quan sát (Đã xong, câu trả lời) chỉ chấm được khi chạy thử, và đã đạt trên Desktop.

## 4. Chỗ sửa trong lúc nghiệm thu

| Phát hiện | Sửa |
|---|---|
| Desktop chỉ nêu lý do cho lỗi định dạng số, lỗi giá trị và lỗi chọn vùng. Gõ cứng kết quả hay cộng từng ô thì gia sư chỉ báo “Chưa đạt”, trong khi chấm thử trên Web có mã lỗi. Bước công thức gợi ý từ diff chưa có phản hồi theo mã lỗi | `excel_core.authoring.suggest` thêm phản hồi cho bước công thức: `hardcoded_value`, `missing_function`, `used_operator_instead` (chỉ với hàm tổng hợp như SUM, đúng như điều kiện chấm), `inconsistent_formula`, `absolute_reference` (khi công thức đáp án có `$`). Giảng viên sửa được như mọi phản hồi khác |
| Điều kiện toàn bài không có mô tả thì Desktop hiện tên loại tiếng Anh: *“Gia sư nhắc ngay: data_unchanged Bấm Ctrl+Z…”* | `preview_text.violation_html` dùng mô tả tiếng Việt của mã lỗi kèm ô bị đổi (*“Dữ liệu gốc của đề bị sửa ở B5.”*), có dấu chấm trước lời nhắc Ctrl+Z |

Các lần trượt khác khi chạy thử đều do script thao tác sai, không phải lỗi sản phẩm. Ví dụ: gõ độ rộng khác hướng dẫn, gõ tiêu đề biểu đồ thiếu chữ, sắp xếp qua COM thiếu `Orientation=1` (quy tắc code mục 2.3). Các lần này được giữ làm ca sai có chủ ý.

## 5. Còn lại

- Với nhóm cấu trúc, sắp xếp/lọc, trang in và biểu đồ, Desktop báo đúng là chưa đạt nhưng chưa nói lý do. Lý do có trong mã lỗi khi chấm thử trên Web. Giảng viên thêm phản hồi theo mã lỗi ở bước để gia sư nói lý do. Phần gợi ý từ diff mới tự sinh phản hồi cho kiểu dữ liệu, nhập liệu và công thức.
- Phần in ra PDF của nhóm trang in (sự kiện in, điều kiện `printed_to_pdf`) không thuộc bộ dữ liệu thử 0.3 và chưa chạy ở bước này. Phần này sẽ ghi riêng khi nghiệm thu đầu cuối.
- Số đo LLM và thời gian soạn: mục 7.

## 6. Bước 10.2 — tình huống khó

Điều kiện xong: không mất dữ liệu ở mọi tình huống. **Đạt cả 5 tình huống.**

| Tình huống | Kiểm thử | Kết quả |
|---|---|---|
| Mở lại ở trình duyệt khác | Playwright `soan-thu-cong.e2e.ts` (có từ GĐ1) | Soạn dở, kể cả khối đang sửa, đóng trình duyệt, mở ở ngữ cảnh khác vẫn đủ. Sửa tiếp rồi lưu thành bản |
| Mất mạng lúc lưu | Playwright `tinh-huong-kho.e2e.ts` (mới) | Ngắt mạng rồi thêm 2 bước: trang báo “Lưu chưa được (mất kết nối?), đang thử lại…”. Đóng trang khi chưa lưu thì trình duyệt hỏi lại; chọn ở lại thì nội dung còn nguyên. Nối mạng lại thì lần thử kế tiếp tự lưu (“Đã lưu trên máy chủ.”). Trình duyệt khác mở thấy đủ 3 bước |
| Hai tab cùng sửa | Playwright `soan-thu-cong.e2e.ts` (có từ GĐ1) | Tab lưu sau được hỏi và tải bản mới nhất, không ghi đè lặng lẽ bản của tab kia |
| Người không có quyền gọi API | pytest `test_role_matrix.py` (mới: `test_every_protected_route_rejects_anonymous_and_wrong_role`) | Gọi thật cả 65 thao tác trong `openapi.yaml`: không đăng nhập đều nhận 401; 54 thao tác không dành cho học viên đều trả 403 với học viên. Test cũ vẫn đối chiếu vai trò trong code với `x-roles` |
| Nhập kịch bản của workbook khác | Playwright `tinh-huong-kho.e2e.ts` (mới) | Xuất JSON từ bài b22 (trang “Bài 01”), nhập vào bài b09 (hai trang tính khác tên, đã có một bước riêng): báo lỗi lệch trang tính, nút áp dụng bị khóa; Hủy thì bước riêng giữ nguyên. Nhập lại, đổi trang tính nguồn: hết lệch; áp dụng sau khi xác nhận “Thay bản đang soạn”; Hoàn tác thì bước riêng quay lại và được lưu, Làm lại thì về bản đã nhập; trang tính trong bản lưu là trang của bài b09 |

Spec mới chạy lặp 3 lần đều đạt. Toàn bộ 16 spec Playwright đạt.

## 7. Bước 10.3 — số đo cho báo cáo mục 5.2

### 7.1. Số lần gọi LLM của luồng thủ công = 0

Mã gọi LLM đã bị gỡ (T5.5), nên không còn nhà cung cấp nào để gắn bộ đếm giả. Bằng chứng là 2 test trong `apps/backend/tests/integration/test_no_llm.py`, chạy trên CI:

- **`test_manual_authoring_flow_runs_with_outbound_network_blocked`.** Test chặn mọi kết nối ra ngoài máy ở mức socket (`connect`, `connect_ex`, tra tên miền). Trong lúc đó, test chạy cả luồng soạn qua API thật trên bài công thức của bộ dữ liệu 0.3:
  - tạo bài, gợi ý bước, “Lấy từ đáp án”;
  - lưu dở, tự kiểm, chấm thử bài làm đúng và sai, rà nhập JSON;
  - lưu thành bản, lấy gói chạy thử Desktop.

  Mọi bước đều chạy được và số lần thử kết nối ra ngoài bằng 0. Thử ngược: gọi `example.com` hoặc một IP ngoài máy thì bị chặn và được ghi nhận.
- **`test_repo_declares_and_imports_no_llm_library`.** Kiểm các file khai báo thư viện (`requirements-dev.txt`, `pyproject.toml` của 3 phần Python, `package.json` của Web) và toàn bộ mã nguồn Python, TypeScript. Không có thư viện LLM nào (`openai`, `anthropic`, `google-genai`, `mistralai`, `cohere`, `ollama`, `langchain`, `litellm`…), không có câu `import` thư viện đó, không có địa chỉ API của Inception Labs.

Key Inception Labs (`mercury-3`, chọn ở T0.4) vẫn nằm trong `apps/backend/.env` của máy phát triển nhưng không còn mã nào đọc tới.

### 7.2. Luồng mới so với luồng AI cũ (T5.8)

Script `scripts/measure_manual_authoring.py` đo luồng mới bằng đúng các chỉ số của [T5.8](t5-8-danh-gia-sinh-kich-ban.md), trên cùng 4 bài:
- luồng mới: dựng bài bằng “Gợi ý từ đề/đáp án”, rồi tự kiểm 3 tầng;
- thời gian là trung vị của 5 lần chạy, đo trên máy thử ở đầu tài liệu.

| Bài | Hợp lệ (3 tầng) | Gọi LLM | Gợi ý bước (ms) | Tự kiểm (ms) | Số bước | Điều kiện | Độ phủ diff | Lỗi chữ gợi ý | Bước đúng | Điều kiện trùng |
|---|---|---|---|---|---|---|---|---|---|---|
| b09 định dạng dữ liệu số | ✅ | 0 | 38 | 57 | 4 | 6 | 100% | 0 | 50% | 62% |
| b22 hàm SUM | ✅ | 0 | 37 | 43 | 2 | 8 | 100% | 0 | 67% | 100% |
| b14 tạo bảng tính | ✅ | 0 | 30 | 41 | 2 | 8 | 100% | 0 | — | — |
| b16 sắp xếp dữ liệu | ✅ | 0 | 22 | 23 | 1 | 1 | 100% | 0 | — | — |

| Chỉ số | Luồng AI cũ (T5.8, `mercury-3`, 12 lần) | Luồng thủ công mới |
|---|---|---|
| Gọi LLM mỗi bài | 1,08 lần, ~5.000 token vào + ~5.000 token ra | **0** |
| Thời gian máy dựng bản nháp | 8,6 s (tối đa 15,7 s) | **22–38 ms** gợi ý bước, cộng 23–57 ms tự kiểm |
| Kết quả giống nhau giữa các lần | Không (LLM khác nhau mỗi lần, phải báo trung bình) | Có (tất định) |
| Hợp lệ 3 tầng | 12/12 | 4/4 |
| Độ phủ diff | 100% | 100% |
| Lỗi chữ gợi ý | 0 | 0 (gợi ý cấp 1–2 để giảng viên viết; cấp 3–4 sinh từ khối) |
| Bước đúng so với kịch bản tay | b22 67%; b09 chưa đo riêng | b22 67%, b09 50% |
| Điều kiện trùng so với kịch bản tay | b09 87%, b22 100% | b09 62%, b22 100% |

**Đọc kết quả**

- Bản nháp được dựng nhanh hơn hơn 200 lần (dưới 40 ms so với 8,6 s), không tốn token, và lần nào chạy cũng cho cùng một kết quả.
- Chỗ thấp hơn ở b09 do cách chia bước, không phải điều kiện sai:
  - Gợi ý gom theo loại việc (định dạng kiểu dữ liệu trước rồi mới nhập, như Bài 08); kịch bản tay chia theo từng cột.
  - Có 5 điều kiện của kịch bản tay mà luồng mới không có:
    - 3 điều kiện `value_type`: `value_equals` của gợi ý đã bắt lỗi số lưu dạng chữ (mã `stored_as_text`, thấy ở nghiệm thu nhóm nhập liệu);
    - 2 điều kiện ở cột Thành tiền: cột này có công thức sẵn trong đề nên không nằm trong diff. Luồng AI cũng không kiểm 2 điều kiện này.
  - Giảng viên thêm được các điều kiện này bằng biểu mẫu.

### 7.3. Thao tác của giảng viên

Chưa đo được thời gian người thật soạn. T5.8 cũng chưa đo thời gian giảng viên rà, sửa bản AI (mục 4 của T5.8). Số liệu dưới đây là số thao tác giao diện tối thiểu, đếm từ spec nghiệm thu `nghiem-thu.e2e.ts`. Không tính việc viết gợi ý cấp 1–2 và chấm thử, là những việc tùy chọn.

| Loại bài | Thao tác | Thời gian chạy tự động (Edge, không có thời gian suy nghĩ) |
|---|---|---|
| Có chênh lệch đề/đáp án, dùng gợi ý (6 nhóm) | 11: tạo bài 6, mở trang soạn 1, gợi ý 2, tự kiểm 1, lưu thành bản 1 | 4–6 s mỗi bài, kể cả chấm thử các bài làm |
| Công thức, đề yêu cầu phương pháp | 23: như trên, thêm 6 thao tác “Lấy từ đáp án” mức 3 cho mỗi hàm | 6,6 s |
| Quan sát, tương tác (soạn tay) | 32: 2 bước, khối Đã xong, câu hỏi 4 ô, điều kiện toàn bài | 5,8 s |

Để có số liệu thời gian thật cho báo cáo, cần giảng viên soạn có bấm giờ trên các bài này. Khi đó dùng các ô trên làm mốc số thao tác.
