# T8.6 — Nghiệm thu soạn thủ công trên bài thật THVP02

**Ngày:** 04/12/2026 · **Môi trường thử:** Windows 10 Pro, định dạng vùng vi-VN, Microsoft 365 Excel 16.0 build 20326, Microsoft Edge (Playwright), Backend và Web dev của repo
**Dữ liệu:** bộ bài *THVP02 — Làm việc với bảng tính Excel cơ bản* của trung tâm: 23 cặp file đề và lời giải (Bài 05–27). Đây là tài liệu của trung tâm, nằm trong thư mục `Excel/` trên máy thử, không đưa lên repo. Tài liệu này chỉ ghi số bài, chủ đề và số liệu đo, không chép nội dung bài.

Câu hỏi cần trả lời: luồng soạn thủ công (không LLM) có dùng được với bài thật của trung tâm chưa. Bằng chứng trước đó ([t8-6-nghiem-thu-soan-thu-cong.md](t8-6-nghiem-thu-soan-thu-cong.md)) mới dùng bộ dữ liệu thử do nhóm tự soạn.

## 1. Kết luận

**Dùng được, sau 12 chỗ sửa (mục 4): 10 ở `excel_core`, giới hạn bước của lược đồ và cách Desktop đọc lại bước đã xong.** Mỗi bài Excel soạn trọn trong một bài, một giao diện soạn (quyết định Q4 trong `docs/thiet-ke/soan-thu-cong.md`).

- **Rà 23 bài.** 20/23 bài ra bước gợi ý ngay; cả 20 biên dịch không lỗi và tự kiểm không có điều kiện chưa đạt. 3 bài còn lại cần soạn tay, đúng như thiết kế:
  - Bài 05, 06: chèn, xóa dòng cột, dùng khối Thao tác cấu trúc;
  - Bài 12: kết quả là file PDF, không phải thay đổi trong workbook.
- **Chạy đầu cuối 8 bài, phủ 7 nhóm của ma trận** (mục 3):
  - Web: tạo bài, gợi ý, tự kiểm, chấm thử bằng chính file lời giải (gia sư báo hoàn thành) và file đề (dừng ở bước đầu), lưu thành bản; 8/8 đạt.
  - Desktop chạy thử trên Excel thật, hai cách:
    - mở chính file lời giải: gia sư tự đi hết mọi bước ở **8/8 bài**, kể cả 35 bước của Bài 14 soạn trong một bài. Mọi điều kiện đều làm đạt được trên Excel thật;
    - học viên giả lập làm từng bước: 7/8 bài đi hết, kể cả bước in PDF của Bài 13. Bài 14 dừng ở 21/35 (mục 3).
- **Những lỗi tìm ra trước khi sửa:**
  - Bài 14 không biên dịch được.
  - 9 bài có bước "đổi chiều cao dòng" giả.
  - Bài 07 và 14 có điều kiện học viên không thể làm đạt trên Excel thật.
  - Bài 15, 26 mất 8–16 giây mỗi lần gợi ý hoặc tự kiểm (sau khi sửa: 3,2 s đo trực tiếp, 6–8 s qua API).

## 2. Cách làm

1. **Rà nhanh 23 bài.** Với mỗi cặp file: gợi ý bước → biên dịch → tự kiểm trên file đề và lời giải.
2. **Web**, script Playwright chạy trên Web dev như giảng viên. Với mỗi bài:
   - tạo bài qua biểu mẫu (file thật, trang tính mở đầu);
   - **Gợi ý từ đề/đáp án**, thêm mọi bước; Bài 13 thêm tay bước "In bảng tính ra PDF" với tiêu chí *Đã in ra PDF*;
   - **Kiểm trên đề và đáp án**;
   - **Chấm thử file bài làm** với file lời giải rồi với file đề;
   - **Lưu thành bản kịch bản**;
   - chụp ảnh từng trang.
3. **Desktop**, chạy thử đúng bản đã lưu trên Excel thật. Script giả lập học viên mở file lời giải ẩn trong cùng Excel, rồi làm lần lượt từng bước gợi ý:
   - chọn vùng của bước;
   - chép đúng các thay đổi của bước sang file chạy thử qua COM: giá trị/công thức, định dạng số, phông, nền, viền, căn lề, gộp ô, kích thước dòng cột, lọc, trang in, thêm trang tính;
   - Bài 13 thêm thao tác xuất PDF.

   Sau mỗi thao tác chờ 4 giây cho gia sư chấm, chụp màn hình và cửa sổ gia sư, ghi điều kiện chưa đạt.
4. **Desktop, mở file lời giải.** Chạy thử đúng bản đã lưu, nhưng file bài làm là chính file lời giải và không thao tác gì. Gia sư phải tự đi hết mọi bước. Cách này kiểm rằng mọi điều kiện đều làm đạt được trên Excel thật (COM đọc gộp ô, viền, màu… khác openpyxl đọc file), không phụ thuộc cách script thao tác.

Script rà, Playwright, Desktop và ảnh chụp nằm trên máy thử, không đưa lên repo vì có dùng file của trung tâm.

## 3. Kết quả 8 bài chạy đầu cuối

| Bài | Nhóm ma trận | Bước | Điều kiện tự kiểm | Độ phủ diff | Chấm thử Web: lời giải / đề | Desktop: học viên giả lập làm từng bước | Desktop: mở file lời giải |
|---|---|---|---|---|---|---|---|
| 07 Địa chỉ ô | Địa chỉ ô, nhiều trang tính | 6 | 25 đạt | 96% | Hoàn thành / dừng bước 1 | 6/6, hoàn thành | 6/6 |
| 10 Ngày tháng | Nhập liệu và định dạng | 6 | 9 đạt | 100% | Hoàn thành / dừng bước 1 | 6/6, hoàn thành | 6/6 |
| 13 Hướng giấy, đánh số trang | Trang in và PDF | 2 gợi ý + 1 tay | 3 đạt, 1 cần Excel | 100% | Dừng ở bước in PDF (đúng) / dừng bước 1 | 3/3, hoàn thành; bước in PDF đạt khi xuất PDF trong Excel | 3/3 (sau khi xuất PDF) |
| 14 Tạo bảng tính | Nhập liệu và định dạng (dựng bảng trên trang mới) | 35 (một bài) | 245 đạt | 100% | Hoàn thành / dừng bước 1 | 21/35: dừng ở bước 22, viền D17 (xem dưới) | 35/35 |
| 15 Lọc dữ liệu | Sắp xếp và lọc | 7 | 23 đạt | 100% | Hoàn thành / dừng bước 1 | 7/7, hoàn thành | 7/7 |
| 16 Sắp xếp dữ liệu | Sắp xếp và lọc | 19 | 98 đạt | 100% | Hoàn thành / dừng bước 1 | 19/19, hoàn thành | 19/19 |
| 22 Hàm tính tổng | Công thức | 9 | 36 đạt | 100% | Hoàn thành / dừng bước 1 | 9/9, hoàn thành | 9/9 |
| 26 LEFT, RIGHT, MID | Công thức | 11 | 28 đạt | 100% | Hoàn thành / dừng bước 1 | 11/11, hoàn thành | 11/11 |

Ghi chú:
- Không có lỗi console hay lỗi máy chủ trên Web.
- Thời gian gợi ý bước trên Web là 1,3–4 s mỗi bài, trừ Bài 15 và 26 (file xuất từ Google Sheets, mục 4 số 4). Hai bài này trước khi sửa mất 8–16 s mỗi lần gợi ý hoặc tự kiểm trên Web. Sau khi sửa: 3,2 s khi đo trực tiếp `excel_core`, 6,4–8,2 s qua API của Backend dev trên máy thử (server chậm hơn đo trực tiếp, chưa tìm ra lý do).
- Bài 14 có 4 bảng trên 4 trang mới. Lúc đầu chạm giới hạn 30 bước/bài và 72 thay đổi không thành bước, nên phải tách bài. Sau khi nâng giới hạn lên 60 (mục 4, số 11), Bài 14 soạn trọn trong một bài: 35 bước, 245 điều kiện, độ phủ 100%; chỉ còn 5 thay đổi chiều cao dòng là nhiễu.
- Bài 14, học viên giả lập: dừng ở bước 22 (bản 35 bước). Viền giữa dòng 16 và 17 của trang "Bài làm - Phiếu Thu" bị mất sau khi script chép viền từng ô quanh các vùng gộp C15:K15, D16:K16, C17:K17. Phát lại đúng các thao tác đó trên Excel riêng thì viền vẫn còn và điều kiện đạt; mở file lời giải thì gia sư đi hết 35/35 bước. Vì vậy đây là chỗ script không tái hiện đúng cách học viên kẻ viền, chưa thấy lỗi của bộ chấm. Cần học viên thật làm Bài 14 để xác nhận.
- Bài 07 còn 1 thay đổi viền không thành bước: cạnh bên trong vùng gộp B20:E20 của đề mà học viên phải bỏ gộp. Phần này giảng viên soạn tay nếu cần.

Rà 23 bài (số bước gợi ý / số điều kiện tự kiểm đạt, độ phủ diff 100% trừ Bài 07 96%):

| Bài | 05 | 06 | 07 | 08 | 09 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 | 26 | 27 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bước | tay | tay | 6 | 11 | 8 | 6 | 10 | tay | 2 | 35 | 7 | 19 | 10 | 2 | 5 | 1 | 2 | 9 | 5 | 2 | 4 | 11 | 10 |
| Điều kiện | | | 25 | 24 | 16 | 9 | 18 | | 3 | 245 | 23 | 98 | 20 | 4 | 8 | 1 | 7 | 36 | 15 | 8 | 16 | 28 | 38 |

## 4. Chỗ sửa

| # | Phát hiện trên bài thật | Sửa |
|---|---|---|
| 1 | 9/23 bài (08, 14, 16, 19, 20, 21, 23, 24, 27) có bước "Đổi chiều cao dòng" giả. Hai file lưu trên hai máy nên chiều cao dòng tự động lệch 0,5–1,75 pt (13,8 ↔ 15): Bài 27 có 975 dòng trống như vậy, chiếm 20/30 bước gợi ý | Lệch ≤ 2 pt là nhiễu: liệt kê "chưa thành bước" kèm lý do, không tạo bước. Thay đổi thật (Bài 05: 18 pt, Bài 06: độ rộng cột 4–7) vẫn thành bước. Bài 19 từ 20 xuống 5 bước, Bài 27 từ 30 xuống 10 |
| 2 | Bài 14 không biên dịch: "Trang tính Phiếu Thu đã có nhóm khác". Bước thêm trang tính rơi về trang mặc định sau các bước của trang khác | Bước thêm trang tính đứng đầu bài; `doc()` nối bước vào nhóm đã có của cùng trang tính |
| 3 | Bài 14 (tạo bảng): học viên dựng 4 bảng trên 4 trang mới nhưng gợi ý chỉ có "thêm trang tính", không kiểm nội dung | So trang mới với trang trống (ô General, không viền, không tô, phông nền là phông hay gặp nhất của trang, trang in mặc định của Excel): gợi ý đủ giá trị, kiểu số, phông, nền, viền, gộp ô, trang in |
| 4 | Bài 15, 26 (file xuất từ Google Sheets lưu định dạng cho cả A1:Z1000) mất 8–16 s mỗi lần gợi ý hoặc tự kiểm: đọc 261.080 ô | Vùng đọc là vùng có nội dung: bỏ ô trống mang kiểu định dạng "nền" của trang (chỉ xét nền, viền, định dạng số, căn lề; phông của ô trống không hiện). File mở một lần cho cả dựng yêu cầu đọc và đọc. Đo trực tiếp còn 3,2 s, qua API 6,4–8,2 s; kết quả gợi ý của 23 bài không đổi |
| 5 | Bài 07: điều kiện phông, căn lề ở ô bị gộp (B17 trong B16:B17). File lời giải còn lưu phông mặc định ở ô đó, nhưng Excel hiện định dạng của ô đầu: học viên không thể đạt | Diff bỏ qua giá trị, phông, nền, căn lề, định dạng số của ô bị gộp; viền vẫn tính (khung ngoài vùng gộp) và chỉ so cạnh nằm trên khung ngoài |
| 6 | Bài 07, 14: điều kiện viền đòi cạnh giữa hai ô của cùng một vùng gộp. Excel không vẽ cạnh đó và bỏ nó khi học viên gộp ô | Điều kiện `border` không chấm cạnh nằm trong vùng gộp (của bài làm hoặc đáp án) |
| 7 | Bài 14: màu chữ theme có tint, openpyxl quy đổi `#21609B`, Excel trả `#215C98` (lệch 4 > ngưỡng 3) | Đo 929 màu theme có tint của 23 file lời giải: 365 khớp đúng, 562 lệch 1–2, 2 lệch 4. Ngưỡng so màu thành ±5 mỗi kênh |
| 8 | Bài 14: điều kiện trang in đòi cả lề, nhưng lề của trang mới theo máy in, không phải việc của bài | Điều kiện trang in chỉ kiểm phần đáp án khác đề (hướng giấy, khổ, vùng in, ép trang…) |
| 9 | Bài 10: ô có số seri đổi sang Short Date bị đếm là thay đổi giá trị chưa phủ (độ phủ 82%) | Cùng số seri, chỉ khác kiểu số/ngày là thay đổi định dạng số; độ phủ 100% |
| 10 | Bài 14 (mở file lời giải trên Desktop): điều kiện phông ở các ô trống H3:R4 trang "Bài làm - Bảng Chấm Công" trượt. Excel lấy phông của định dạng cả dòng (Times New Roman 12), openpyxl đọc phông mặc định (Aptos Narrow 11) | Đổi phông của ô trống ở cả đề lẫn đáp án không phải thay đổi (phông ô trống không hiện) |
| 11 | Bài 14 cần 38 bước (sau sửa số 10 còn 35) nhưng mỗi bài tối đa 30 bước; phần dư không thêm được, kể cả khi tạo bài thứ hai từ cùng bộ file | Một bài Excel soạn trọn trong một bài: giới hạn 60 bước ở lược đồ kịch bản v1 (`steps.maxItems`), lược đồ `authoring/1` (bước của một nhóm), gợi ý từ diff và Web. Nới lỏng nên kịch bản cũ vẫn hợp lệ; Backend đã nhận 60 bước ở kết quả chạy thử |
| 12 | Desktop đọc lại vùng của mọi bước đã xong mỗi lượt chấm (để phát hiện bước cũ bị phá): ở Bài 14, đọc COM mất 5 s ở bước 9 và 20 s ở bước 33 | Mỗi lượt chỉ đọc 8 điều kiện của bước đã xong, xoay vòng qua các lượt; sau vài lượt mọi điều kiện được đọc lại. Đọc COM còn 0,2–6 s (phần còn lại là chính bước đang làm) |
| 13 | Người dùng chạy thử Bài 14 trên Desktop: bước 1 (thêm 4 trang "Bài làm - …") hiện "Chọn vùng A1" và khoanh ô A1, nên người thử tưởng bước kiểm ô A1 và không biết phải làm gì | Thao tác dẫn mới `add_sheet` (khối Chọn trang tính, tùy chọn Thêm trang tính mới): Desktop khoanh nút +, rồi khoanh tab vừa thêm và nhắc nhấp đúp gõ đúng tên; xong trang này thì sang trang kế. Gợi ý từ diff sinh mỗi trang mới một khối; tầng 2 (Python và Web) bắt buộc có điều kiện Trang tính tồn tại cho trang đó |

Mỗi chỗ sửa có test trong `packages/excel_core/tests` và `apps/desktop/tests`, dựng dữ liệu nhỏ mô phỏng đúng tình huống, không dùng file của trung tâm.

## 5. Còn lại

- **Bài 05, 06 (chèn, xóa dòng cột) và Bài 12 (in PDF) cần soạn tay.** Đúng thiết kế, nhưng lần này chưa chạy đầu cuối. Khối Thao tác cấu trúc đã được nghiệm thu trên dữ liệu thử kiểu bài 06 (`bai-06.e2e.ts`); bước in PDF đã đạt trên Desktop ở Bài 13.
- **Gợi ý chưa có tên cột ở một số bài.** Ví dụ "Tính F13:F15 bằng hàm SUM" khi tiêu đề cột không nằm ngay trên vùng. Giảng viên sửa tên bước và viết gợi ý cấp 1–2.
- **Lời nhắc khi làm sai.** Desktop chỉ nêu lý do qua phản hồi theo mã lỗi; gợi ý từ diff mới tự sinh phản hồi cho kiểu dữ liệu, nhập liệu và công thức. Với bài định dạng, lọc, trang in, giảng viên cần thêm phản hồi.
- **Giới hạn của harness Desktop.** Script chép thay đổi từ lời giải, không thao tác chuột trên Ribbon như học viên thật. Nó chứng minh *điều kiện chấm được và đạt được trên Excel thật*, chưa đánh giá độ dễ hiểu của lời dẫn. Việc đó cần học viên thật thử ở nghiệm thu đầu cuối giao bài.
