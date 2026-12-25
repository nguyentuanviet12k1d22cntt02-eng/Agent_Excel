# Kế hoạch: AI soạn quy trình hướng dẫn

**Trạng thái:** trưởng nhóm duyệt ngày 24/12/2026. Giai đoạn 1 xong ngày 24/12/2026: AI đang bật trên trang thật và đã soạn thử một bài nhóm tự soạn ([kết quả](../task/t5-5-ai-viet-loi.md#4-chạy-thật)). Giai đoạn 3 và 4 đã lên trang thật (AI đọc đề và chia bước, tự kiểm, tự sửa lời); giai đoạn 5 có màn hình duyệt. Giai đoạn 2 xong ngày 25/12/2026: chốt `mercury-3`, mức suy luận mặc định ([bảng so](../task/t5-8-danh-gia-sinh-kich-ban.md#6-so-mô-hình-với-bản-ai-tự-chia-bước-đêm-24-rạng-25122026)); trên 19 bài giữ kín của trung tâm khớp bản tay 88%, đúng thứ tự 97% ([số liệu](../task/t5-8-danh-gia-sinh-kich-ban.md#7-đo-trên-bài-của-trung-tâm-25122026)). **Mercury API ngừng sau 28/12/2026, phải chọn nhà cung cấp mới.** Giai đoạn 6: AI soạn 5 bài mới trên trang thật, 3/24 bước phải sửa, chờ dưới 1 phút ([số liệu](../task/t5-8-danh-gia-sinh-kich-ban.md#5-thử-thật-với-phiên-bản-ai-đọc-đề-24122026)); còn người làm thử bằng app. Cách làm: [t5-5, mục 5](../task/t5-5-ai-viet-loi.md#5-ai-đọc-đề-tự-kiểm-và-màn-hình-duyệt).
**Task liên quan:** T5.5 (tác tử sinh kịch bản), T5.9 (theo quy trình trong đề), T5.8 (đánh giá).

## 1. Mục tiêu

Giảng viên tải file đề và file lời giải lên, bấm **Soạn bằng AI**, vài phút sau có bản nháp đủ các bước theo đúng thứ tự đề bài, đã tự kiểm. Giảng viên đọc lại, sửa chỗ được đánh dấu, rồi duyệt và phát hành như hiện nay.

AI không tự duyệt và không tự phát hành. Kế hoạch này vẫn cần file lời giải: thiếu nó thì không có gì để chấm.

## 2. Hiện trạng

**Đã có, dùng lại được**

- Khung gợi ý tự động từ chênh lệch đề và lời giải (`authoring/suggest.py`), không dùng AI.
- AI viết lời cho khung đó: tên bước, yêu cầu, gợi ý cấp 1–2, ý nghĩa tham số ([t5-5](../task/t5-5-ai-viet-loi.md)). Trước giai đoạn 1, trang thật tắt vì máy chủ chưa có khóa.
- Biên dịch, tự kiểm trên đề và lời giải, chấm thử, mô phỏng thao tác cấu trúc, ghi thao tác, chạy thử trên Desktop.
- Hàm đọc chữ trong hình vẽ của file đề (`readers/shapes.py`), chưa nơi nào gọi tới.

**Còn thiếu**

- **AI chưa đọc đề.** Nó chỉ thấy khung bước và ô "đề bài dạng chữ", mà ô này thường bỏ trống. Vì vậy AI chưa sắp thứ tự, chưa gộp hay tách bước theo câu hỏi.
- **Thao tác không để lại dấu vết trong lời giải bị mất**: đặt vùng in rồi xóa, đổi tên vùng rồi xóa.
- **Không phân biệt được việc của đề và khác biệt thừa**: định dạng riêng của file lời giải, câu trả lời ngắn (L26, L28), thao tác Replace (L25).

**Số đo xuất phát (24/12/2026).** So khung tự động với 39 kịch bản đã soạn tay (Mở Rộng, Nâng Cao, hai bài ứng dụng):

| Chỉ số | Kết quả |
|---|---|
| Bước soạn tay có một bước gợi ý cùng vùng ô (trùng từ 50%) | 261/335 (78%) |
| Số bước gợi ý | 375 (tay: 335) |
| Đúng thứ tự, trung bình mỗi bài | 92% |
| Bài yếu nhất | Nhân sự 7/30 bước; Mở Rộng 02 0/5, 06 2/7, 04 4/9; Nâng Cao 10 đúng thứ tự 31% |

Số này chỉ so vùng ô, chưa so nội dung điều kiện. Nhiều bản soạn tay được sửa từ chính gợi ý, nên 78% có thể cao hơn thực tế với bài mới.

## 3. Cách làm

Giữ quyết định A8 và A10 trong [kien-truc.md](../thiet-ke/kien-truc.md): **AI hiểu đề, chia bước và viết lời; code dựng điều kiện chấm và kiểm lại.** Lần thử để AI tự viết điều kiện (T2.6) chỉ đúng 7/12 và có bịa số. Sau khi tách việc, 12/12 lần sinh đều hợp lệ.

| # | Khâu | Ai làm | Kết quả |
|---|---|---|---|
| 1 | Gom dữ liệu: chữ trong ô, chữ trong hình vẽ, đề dạng chữ, danh sách thay đổi có mã số | Code | Hồ sơ bài |
| 2 | Lập dàn ý: chia bước theo câu hỏi, sắp thứ tự, gán từng thay đổi vào bước hoặc ghi "đề không yêu cầu", kèm mã câu đề làm căn cứ | AI | Dàn ý theo lược đồ đóng |
| 3 | Dựng bước: vùng ô, nút Ribbon, điều kiện chấm; mô phỏng thao tác không để lại dấu vết | Code | Tài liệu soạn |
| 4 | Viết lời, gợi ý cấp 1–2 theo mẫu các bài đã duyệt | AI | Lời đã lọc |
| 5 | Tự kiểm: lời giải phải đạt, đề phải chưa đạt, bài cố ý sai phải bị bắt, lời không lộ đáp án | Code | Danh sách lỗi |
| 6 | Sửa phần bị lỗi, tối đa 2 vòng; còn lỗi thì đánh dấu cho giảng viên | AI + code | Bản nháp |

Các chốt chặn:

- AI chỉ chọn trong danh sách có mã. Mã lạ, thay đổi bị bỏ sót hay gán hai lần đều bị trả lại.
- Thay đổi "đề không yêu cầu" không biến mất: giảng viên thấy danh sách và thêm lại được.
- AI hỏng hoặc hết lượt thì dùng khung tự động như hiện nay, không mất bản đang soạn.
- Chữ trong file đề là dữ liệu. Đề có câu "ra lệnh" cho AI thì AI vẫn chỉ trả về được theo lược đồ.

## 4. Các giai đoạn

Mỗi giai đoạn dùng được ngay và có điểm dừng để duyệt.

| GĐ | Việc | Xong khi | Cỡ |
|---|---|---|---|
| **1. Bật AI viết lời** | Trang quản trị nhập khóa, địa chỉ, mô hình (chỉ quản trị viên); khóa lưu mã hóa trong bảng, không bao giờ trả lại Web; nút Thử kết nối; ghi số token và giới hạn tháng; chuyển lời nhắc ra `ai/prompts/` | Nút Soạn bằng AI hiện trên trang thật và soạn được một bài | Vừa |
| **2. Bộ đo** | Lệnh chạy cả bộ bài, so với bản soạn tay, xuất bảng điểm; tách bài dùng để chỉnh lời nhắc và bài giữ kín để chấm; so mô hình | Có bảng điểm cho ít nhất hai mô hình, chốt được mô hình | Vừa |
| **3. AI đọc đề, lập dàn ý** | Khâu 1–3 ở mục 3; chạy nền, có tiến độ, vì bài dài vượt thời gian chờ của một yêu cầu web | Đạt mục tiêu ở mục 5 trên bài giữ kín | Lớn |
| **4. Tự kiểm và tự sửa** | Khâu 5–6; bộ tạo bài cố ý sai; thao tác không để lại dấu vết | Mọi bản nháp biên dịch được; chỗ chưa chắc đều được đánh dấu | Lớn |
| **5. Màn hình duyệt** | Câu đề đặt cạnh từng bước; nhãn "Đã kiểm" hoặc "Cần xem"; nút Viết lại bước này kèm yêu cầu của giảng viên; danh sách "đề không yêu cầu" | Soạn xong một bài mới mà không mở trình soạn thủ công cho các bước "Đã kiểm" | Vừa |
| **6. Thử thật** | Soạn 5 bài chưa từng soạn, làm trọn trên Desktop, đo thời gian và tỷ lệ bước phải sửa | Có số liệu T5.8 cho mục 5.2 của báo cáo | Vừa |

Lỗi gợi ý không cần AI (L22, L24, L29, T21) sửa trong giai đoạn 3, vì AI dựng trên khung đó.

**Không làm đợt này:** soạn khi không có lời giải, AI trả lời học viên trên Desktop, Mail Merge, tìm giáo trình bằng embedding.

## 5. Mục tiêu đo được

| Chỉ số (bài giữ kín) | Hiện tại | Mục tiêu |
|---|---|---|
| Bước khớp bản soạn tay | 88% (19 bài giữ kín của trung tâm, 3 lượt, 25/12/2026) | ≥ 90% |
| Đúng thứ tự | 97% (19 bài giữ kín của trung tâm, 3 lượt) | ≥ 97% |
| Điều kiện đạt trên lời giải, chưa đạt trên đề | 100% (18 bài nhóm, 54 lượt) | 100% |
| Lời bịa địa chỉ hoặc lộ đáp án | 0 (18 bài nhóm, 54 lượt) | 0 |
| Bước giảng viên phải sửa | 12,5% (3/24, 5 bài mới) | ≤ 20% |
| Thời gian chờ một bài | trung bình 35 giây, lâu nhất 2 phút 42 giây (39 bài của trung tâm, 3 lượt) | ≤ 3 phút |

Giai đoạn 2 đo lại mức hiện tại trên riêng nhóm bài giữ kín. Các mục tiêu là đề xuất, chỉnh lại được sau lần đo đó.

## 6. Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| **Mercury API ngừng sau 28/12/2026** | Đổi nhà cung cấp ở trang Cài đặt AI (Claude, hoặc hãng có API tương thích OpenAI), đo lại bằng bộ 39 bài. Trung tâm phải đồng ý với nhà cung cấp mới. Soạn thủ công, app và bài đã phát hành không phụ thuộc AI |
| Đề và lời giải của trung tâm được gửi tới nhà cung cấp AI | Chỉ gửi đề, tiêu đề cột, công thức và vài dòng mẫu; che họ tên, CCCD, số điện thoại, số tài khoản. Cần trung tâm đồng ý trước khi bật |
| Chi phí vượt kinh phí | Giới hạn token mỗi bài và mỗi tháng, chạm mức thì tự tắt. Ước tính tiền sau giai đoạn 2, khi có số token thật và giá hiện hành |
| Máy chủ Free: 512 MB, ngủ sau 15 phút | Mỗi lúc soạn một bài; tiến độ lưu trong CSDL; máy chủ khởi động lại thì báo "bị gián đoạn" và cho chạy lại |
| Lộ khóa API | Mã hóa bằng khóa bí mật sẵn có của máy chủ; chỉ quản trị viên ghi được; không in ra nhật ký |
| AI cho kết quả khác nhau mỗi lần | Mỗi bài trong bộ đo chạy 3 lần, báo cả mức thấp nhất |
| Giảng viên tin AI rồi duyệt nhanh | Nhãn "Cần xem"; bước xuất PDF vẫn bắt buộc chạy thử trên Desktop |

## 7. Cần quyết định trước khi làm

1. **Có được gửi đề và lời giải của trung tâm tới nhà cung cấp AI không?** Nếu chưa, giai đoạn 1–2 chỉ chạy với bài do nhóm tự soạn.
2. **Nhà cung cấp.** Đề xuất bắt đầu bằng `mercury-3` đã chốt ở [T0.4](../task/t0-4-chon-llm.md), rồi so với một mô hình mạnh hơn ở giai đoạn 2.
3. **Mức chi tối đa mỗi tháng** trong kinh phí 4.950.000 đ của đề tài.
