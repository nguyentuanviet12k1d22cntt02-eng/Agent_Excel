# T5.8 — Đánh giá chất lượng sinh kịch bản bằng AI

**Task:** T5.8 · **Báo cáo:** mục 5.2 (đánh giá kỹ thuật) · **Ngày chạy:** 07/11/2026 · **Mô hình:** Inception `mercury-3`
Mục 1–4 là báo cáo lịch sử của phiên bản sinh kịch bản cũ; mã sinh và lệnh đánh giá đó đã được gỡ trong T5.5. **Kết quả của phiên bản hiện tại ở [mục 5](#5-thử-thật-với-phiên-bản-ai-đọc-đề-24122026).**

## 1. Cách đánh giá

- **Bài:** 4 bài do nhóm tự soạn, số liệu giả (`packages/excel_core/tests/fixtures/`). b09 và b22 có **cùng bố cục** với bài gốc của trung tâm, nên so được với 2 kịch bản viết tay (`schemas/tutor-script/v1/examples/`). b14 (tạo bảng: gộp ô, phông, nền, viền) và b16 (sắp xếp) chưa có kịch bản tay, chỉ đo độ hợp lệ.
- **Mỗi bài sinh 3 lần**: LLM cho kết quả khác nhau giữa các lần với cùng đầu vào (T2.6), nên báo trung bình.
- **Quy trình sinh** đúng như khi giảng viên bấm "Sinh" trên Web (T5.5): phân tích bài tất định → LLM chia bước và viết lời → dựng kịch bản v1 → kiểm 3 tầng → còn lỗi thì gửi lỗi cho LLM sửa, tối đa 3 lần. Lần chạy này không gắn giáo trình (RAG không tham gia).

| Chỉ số | Ý nghĩa |
|---|---|
| Hợp lệ | Kịch bản cuối qua cả 3 tầng: lược đồ, tham chiếu chéo, tự kiểm trên file đề/đáp án |
| Số lần gọi | Số lần gọi LLM (1 = đạt ngay; > 1 = có vòng tự sửa) |
| Độ phủ diff | Phần thay đổi đề → đáp án có điều kiện cùng loại kiểm tới |
| Lỗi chữ gợi ý | Địa chỉ ô hoặc số liệu không có thật trong chữ (lỗi chính của T2.6) |
| Bước đúng | Phần bước của kịch bản tay có một bước AI làm đúng việc đó (vùng mục tiêu trùng, Jaccard ≥ 0,5) |
| Điều kiện trùng | Phần điều kiện của kịch bản tay mà kịch bản AI cũng kiểm (cùng loại, phủ vùng) |

## 2. Kết quả

| Bài | Hợp lệ (3 tầng) | Số lần gọi | Thời gian AI (s) | Token vào / ra | Số bước AI (tay) | Độ phủ diff | Lỗi chữ gợi ý | Bước đúng | Điều kiện trùng |
|---|---|---|---|---|---|---|---|---|---|
| b09 định dạng dữ liệu số | 3/3 | 1,3 | 13,8 | 7.471 / 8.840 | 5,3 (6) | 100% | 0 | 100% | 87% |
| b22 hàm SUM | 3/3 | 1,0 | 7,3 | 4.321 / 4.312 | 2,0 (3) | 100% | 0 | 67% | 100% |
| b14 tạo bảng tính | 3/3 | 1,0 | 8,0 | 4.435 / 4.716 | 3,0 | 100% | 0 | — | — |
| b16 sắp xếp dữ liệu | 3/3 | 1,0 | 5,2 | 4.044 / 2.756 | 1,0 | 100% | 0 | — | — |
| **Chung (12 lần)** | **12/12** | **1,08** | **8,6** (tối đa 15,7) | 5.068 / 5.156 | | **100%** | **0** | | |

**So với lần thử đầu (T2.6, cùng mô hình, AI tự viết cả điều kiện):**

| | T2.6 | T5.5 |
|---|---|---|
| Điều kiện hợp lệ khi tự kiểm (b09) | 7/12 | 100% |
| Bịa số liệu, ghi địa chỉ ô trong gợi ý | Có (b09) | 0/12 lần |
| Bảo học viên gõ vào cột đã có công thức | Có (b09) | Không: cột được bảo vệ bằng điều kiện toàn bài |
| Vùng nguồn chép số liệu | Sai cột (D18:D22) | Đúng (F18:F22…): do code tìm, không do AI |

## 3. Nhận xét

1. **Tách việc "tất định" khỏi việc "viết lời" là thay đổi quyết định chất lượng.** AI không còn viết tham số điều kiện (số lẻ, vùng, hàm…) mà chỉ chia bước và viết lời; điều kiện suy ra từ chính file đáp án nên luôn đúng trên đáp án. Mã thay đổi, nút Ribbon, mã lỗi là danh sách đóng trong lược đồ structured output nên AI không bịa được.
2. **b22 "bước đúng" 67%** do khác cách chia bước, không phải sai: kịch bản tay tách "tính ô đầu tiên" và "sao chép xuống" thành 2 bước; AI gộp thành một bước "Tổng tiền cho từng ngày" (cùng điều kiện: có SUM, sao chép nhất quán, đúng giá trị). Điều kiện trùng vẫn 100%.
3. **b09 "điều kiện trùng" 87%**: 2/15 điều kiện của kịch bản tay không có trong bản AI, đều ở cột Thành tiền (công thức có sẵn trong đề): `formula_matches_r1c1` và `value_equals`. Bước phân tích bảo vệ cột này bằng điều kiện toàn bài `is_formula` (gõ đè thì phản hồi ngay), không coi là việc của một bước. Đây là chỗ giảng viên duyệt có thể thêm nếu muốn.
4. **Thời gian** 4–16 s mỗi bài, đạt NFR-03 (≤ 60 s). Một lần b09 cần vòng tự sửa (lần gọi thứ 2).
5. **Lỗi hiểu ngữ cảnh** gặp khi phát triển: AI gọi mỗi dòng của b22 là "món hàng" (thật ra là ngày). Đã sửa bằng cách đưa thêm cho AI cột nhận dạng dòng ("mỗi dòng ứng với một Ngày"); 3 lần chạy chính thức đều gọi đúng.

## 4. Giới hạn và việc tiếp theo

- **Bài tự soạn.** Bố cục giống b09/b22 gốc nhưng số liệu và chữ là của nhóm.
- **"Tỷ lệ bước phải sửa"** (so bản AI với bản giảng viên sửa, `origin = ai_edited`) cần dữ liệu thật từ giảng viên dùng Web (GĐ6, GĐ8). Các bản lưu trong `script_versions` còn thông tin nguồn gốc `ai` và `ai_edited`.
- **Chất lượng lời gợi ý** (đúng sư phạm, dễ hiểu) chưa đo tự động: cần giảng viên chấm theo thang (gợi ý cho GVHD: 1–5 điểm cho từng cấp gợi ý của 10 bước ngẫu nhiên).
- **RAG** chưa tham gia lần đánh giá này (chưa có giáo trình công khai). Khi có giáo trình trung tâm: so có/không có đoạn giáo trình trong prompt.

## 5. Thử thật với phiên bản AI đọc đề (24/12/2026)

Cách làm mới ở [t5-5, mục 5](t5-5-ai-viet-loi.md#5-ai-đọc-đề-tự-kiểm-và-màn-hình-duyệt): AI đọc đề, chia bước, viết lời; code dựng điều kiện chấm và tự kiểm.

**Cách thử.** 5 bài nhóm tự soạn, số liệu giả, chưa từng soạn trước đó (`scripts/build_ai_trial_lessons.py`). Mỗi bài tải lên trang thật, bấm **Soạn bằng AI** một lần (`mercury-3`), rồi đọc từng bước.

| Bài | Số bước | AI tự báo | Bước dùng được ngay | Thời gian chờ |
|---|---|---|---|---|
| 1. Hóa đơn | 5 | 5 đã kiểm | 4/5 | khoảng 45 s |
| 2. Bảng điểm | 4 | 4 đã kiểm | 4/4 | khoảng 47 s |
| 3. Phí giao hàng (2 trang tính) | 4 | 4 đã kiểm | 4/4 | dưới 40 s |
| 4. Lịch trực | 6 | 6 đã kiểm | 5/6 | khoảng 20 s |
| 5. Chấm công, sắp xếp | 5 | 4 đã kiểm, 1 cần xem | 4/5 | 25–30 s |
| **Chung** | **24** | | **21/24 (88%)** | dưới 1 phút |

Bước phải sửa: 3/24 (**12,5%**, mục tiêu ≤ 20%). Không gặp lời bịa số liệu hay lộ đáp án ở phần đã đọc.

**Ba bước phải sửa và cách xử lý** (sửa ngày 24/12/2026, cho AI soạn lại cả 3 bài trên trang thật để xác nhận):

| Bài | Vấn đề | Nguyên nhân | Đã sửa |
|---|---|---|---|
| 1, bước 5 | Định dạng tiền thiếu 2 cột | Phần mềm tưởng định dạng do Excel tự chép theo công thức | Chỉ bỏ qua khi ô nguồn có sẵn định dạng đó trong đề |
| 4, bước 4 | Lời ghi cột rộng 13,29 trong khi đề ghi 14 | File lời giải đặt lệch số | Sửa file; đề và lời giải lệch cỡ dòng, cột thì bước chuyển thành "Cần xem" |
| 5, câu e | "Tính xong rồi sắp xếp" bị hiểu thành nhập dữ liệu. AI có báo "Cần xem" | Chưa nhận ra lượt sắp xếp khi bảng có cột tính thêm | Nhận ra sắp xếp; bước tính so theo cột khóa (`row_key`) |

**Soạn lại sau khi sửa:** bài 1 đủ các cột tiền (D4:G10); bài 5 đủ 5 bước, có bước sắp xếp, cả 5 "đã kiểm"; bài 4 chuyển bước độ rộng cột thành "Cần xem" (bài trên trang thật vẫn dùng file lời giải lệch số). Lượt này dùng để kiểm chỗ sửa, không tính vào tỷ lệ ở trên.

**Làm trên Excel thật.** Máy làm lần lượt các bước do phần mềm dựng cho 5 bài (bản đã sửa, 23 bước), chấm bằng phần chấm của app Desktop: làm đúng qua 23/23 bước, chưa làm bị giữ lại 23/23 bước. Lượt này dùng khung bước của phần mềm, không phải đúng bản AI đã chia, và chưa có người làm bằng app.

**Giới hạn**

- Mẫu nhỏ: 5 bài, mỗi bài soạn một lần. Người đọc và chấm "dùng được ngay" cũng là bên phát triển, chưa phải giảng viên.
- Bài nhóm tự soạn ngắn hơn bài của trung tâm. Phải đo lại khi trung tâm đồng ý gửi bài cho nhà cung cấp AI.
- Gợi ý từng cấp mới lọc bằng máy, chưa đọc hết từng câu.
- Bài có `row_key` cần app Desktop mới hơn 0.6.11.
- So các mô hình: xem mục 6.

## 6. So mô hình với bản AI tự chia bước (đêm 24 rạng 25/12/2026)

`scripts/evaluate_ai_authoring.py`: 18 bài nhóm tự soạn, mỗi bài 3 lượt, tức 54 lần soạn mỗi lựa chọn, không lần nào lỗi. 9 bài giữ kín không dùng khi chỉnh lời nhắc.

**9 bài giữ kín**

| | Không dùng AI | `mercury-3` | `mercury-3`, suy luận cao | `mercury-2.5` |
|---|---|---|---|---|
| Bước có lời không lỗi | 91% | 100% | 100% | 100% |
| Kịch bản hợp lệ | 100% | 100% | 100% | 100% |
| Lời lộ đáp án, bịa số, ghi địa chỉ ô | 0 | 0 | 0 | 0 |
| Bước phần mềm tự kiểm đạt | — | 74% | 70% | 67% |
| Bước khớp bản soạn tay (1 bài) | 33% | 44% | 67% | 28% |
| Đúng thứ tự (1 bài) | 100% | 58% | 61% | 33% |
| Độ phủ thay đổi | 100% | 85% | 88% | 85% |
| Giây mỗi bài | 0 | 15 | 42 | 10 |
| Token mỗi bài | 0 | 10.128 | 20.085 | 7.827 |

9 bài để chỉnh lời nhắc: lời không lỗi 99–100%, độ phủ 100%, đúng thứ tự 100%, khớp bản tay 83% ở cả ba lựa chọn; bước tự kiểm đạt lần lượt 90%, 81%, 90%.

**Đọc số liệu**

- **Độ phủ 85–88% phần lớn là AI làm đúng.** Ở hai bài thao tác cột, đề chỉ ghi "Chèn cột", "Ẩn cột" còn lời giải có thêm in đậm, định dạng số. AI xếp phần thừa vào "đề không yêu cầu", giảng viên thêm lại được.
- **Khớp bản tay và thứ tự chưa kết luận được:** trong nhóm giữ kín chỉ một bài (b09) có bản soạn tay đủ để so, và đề bài đó không quy định thứ tự nhập, định dạng. Mục tiêu 90% và 97% của kế hoạch **chưa kiểm được**; cần đo trên bài của trung tâm.
- `mercury-2.5` hay gộp nhiều định dạng khác nhau vào một bước (b09 còn 2–3 bước, bản tay 6 bước).

**Chốt: `mercury-3`, mức suy luận mặc định.** Lời sạch như nhau. Mức cao chia bước b09 tốt hơn nhưng chậm gần gấp ba và tốn gấp đôi token, chưa đủ căn cứ từ một bài. Giới hạn 1.000.000 token mỗi tháng đủ cho khoảng 100 bài cỡ này.

> **Mercury API ngừng sau ngày 28/12/2026** ([thông báo của Inception](https://docs.inceptionlabs.ai/support/wind-down)). Số liệu Mercury ở tài liệu này là của giai đoạn trước ngày đó. Đổi nhà cung cấp thì phải đo lại bằng cùng lệnh.

## 7. Đo trên bài của trung tâm (25/12/2026)

Trung tâm đồng ý gửi đề và lời giải cho nhà cung cấp AI ngày 25/12/2026. Bộ đo gồm **39 bài đã có bản soạn tay** (335 bước): 20 bài dùng để chỉnh, 19 bài giữ kín để chấm. Nội dung bài và bộ đo không nằm trong repo. Mô hình `mercury-3`, mức suy luận mặc định, vòng 1 mỗi bài một lượt, vòng 2 mỗi bài ba lượt, không lượt nào lỗi.

**Đổi thước đo trước khi đo.** Bước không có ô đích (cỡ dòng, cột, xuất PDF) trước đây luôn bị tính là sai; nay so theo dòng, cột mà điều kiện nhắc tới. Các số "khớp bản tay" ở đây không so trực tiếp với mục 6.

**19 bài giữ kín**

| | Không dùng AI | Vòng 1 | Vòng 2, sau khi sửa (3 lượt, thấp nhất – cao nhất) | Mục tiêu |
|---|---|---|---|---|
| Bước khớp bản soạn tay | 84% | 83% | **88%** (87–88%) | ≥ 90% |
| Đúng thứ tự | 94% | 98% | **97%** (96–98%) | ≥ 97% |
| Bước có lời không lỗi | 66% | 96% | 98% (97–98%) | |
| Bước phần mềm tự kiểm đạt | 57% | 73% | 73% (65–89%) | |
| Bước cần xem, mỗi bài | — | 1,9 | 2,2 (0,8–3,0) | |
| Kịch bản hợp lệ | 100% | 100% | 100% | 100% |
| Bài làm sai mà chấm đạt | 0 | 0 | 0 | 0 |
| Giây mỗi bài | 0 | 32 | 33 (lâu nhất 130) | ≤ 180 |
| Token mỗi bài | 0 | 27.080 | 26.721 | |

20 bài để chỉnh: khớp bản tay 82% → 78% → 87% (84–89%), đúng thứ tự 97% → 98% → 99%. Lâu nhất 162 giây (bài 40 bước).

**Vòng 1 thua cả khi không dùng AI, vì gộp quá tay.** Dàn ý của AI xếp nhiều việc vào một bước, và phần mềm làm theo. Đã sửa:

- Hai cột công thức khác nhau, các thao tác PivotTable, tạo Table và đặt tên, các kiểu số khác nhau **luôn là bước riêng** (`separate_work`), dù AI xếp chung. Dòng tổng của từng nhóm vẫn gộp được.
- AI viết quá dài bị cắt thì chia đôi phần đang viết, không gửi lại y nguyên. Bài 40 bước trước mất 190 giây, sau khi sửa mọi lượt đều dưới 3 phút.
- Số có dấu chấm nghìn ("200.000") không còn bị báo là số lạ khi công thức viết 200000.

**Chưa đạt và giới hạn**

- Thứ tự đạt mục tiêu; khớp bản tay còn thiếu khoảng 2 điểm phần trăm. Tỷ lệ bước tự kiểm đạt dao động mạnh giữa các lượt (65–89%) do cách báo, không phải do lời AI: file ghi ít câu đề mà AI gắn được câu đề cho một vài bước thì mọi bước còn lại bị đánh dấu "không thấy câu đề"; không gắn được bước nào thì chỉ báo một lần cho cả bài. Từ sau lần đo này, quá nửa số bước thiếu câu đề thì báo một lần cho cả bài. Số của lần đo sau vì vậy không so trực tiếp được với cột này.
- Bài có việc không để lại dấu trong file (đặt vùng in rồi xóa, xuất PDF, sửa đi sửa lại một ô) vẫn khớp thấp, 29–44%: so đề với lời giải không thấy các việc đó. Phần mềm liệt kê câu đề chưa thành bước để giảng viên tự thêm.
- Khác bản soạn tay không có nghĩa là sai: cùng một đề có nhiều cách chia bước.
- Mức suy luận cao chưa đo được: bài dài nhất bị cắt cả hai lần thử, và dịch vụ sắp ngừng nên không đo lại.
- Giới hạn 1.000.000 token mỗi tháng đủ cho khoảng 35–40 bài cỡ này.
