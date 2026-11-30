# Kế hoạch triển khai soạn bài tập Excel thủ công

**Cập nhật 21/11/2026:** theo yêu cầu xây dựng lại, trang soạn hiện chỉ giữ **Sơ đồ kịch bản**, thêm bước,
kéo đổi thứ tự và lưu. Các biểu mẫu, khu vực cấu hình và công cụ soạn cũ đã được gỡ khỏi Web. Những phần
bên dưới mô tả mục tiêu nghiệp vụ để thiết kế lại, không phải toàn bộ tính năng đang có trên giao diện.

**Cập nhật 28/11/2026:** các bước triển khai chi tiết, kèm kiểm thử từng bước và thiết kế lưu trữ trên máy chủ,
nằm ở [kế hoạch xây dựng lại trình soạn thủ công](ke-hoach-xay-dung-lai-soan-thu-cong.md).

## 1. Mục tiêu và phạm vi

Giảng viên có thể đi từ bài tập chưa có kịch bản đến bản phát hành cho học viên, bằng Web quản trị và chế độ chạy thử trên Desktop. Luồng này chạy khi Backend không có khóa LLM, khi nhà cung cấp từ chối vì hết hạn mức hoặc khi dịch vụ AI gián đoạn. Giảng viên dùng biểu mẫu trong Web cho mọi kiểu thao tác, điều kiện kiểm chứng và trường kịch bản thuộc phạm vi đã nghiệm thu.

Một **bài tập** gồm thông tin, đề bài, file Excel đề và file Excel đáp án. Một **kịch bản** gồm các bước hướng dẫn và tiêu chí kiểm chứng cho bài đó. Kế hoạch dựa trên việc giảng viên chuẩn bị hai workbook trong Excel rồi tải lên, theo hợp đồng học liệu hiện có. Phạm vi nghiệm thu căn cứ vào ma trận dạng bài và khả năng đọc, chấm, hướng dẫn trên những bản Excel được chọn để triển khai.

> Tạo bài và tải hai workbook → Soạn và lưu dở → Lưu thành phiên bản nháp → Tự kiểm và chạy thử → Duyệt và phát hành → Giao bài và thực hành.

## 2. Hiện trạng và phần còn thiếu

| Phần | Đã có | Khoảng trống cần xử lý |
|---|---|---|
| Học liệu | Tạo bài bằng file đề và đáp án `.xlsx`, xem trước trang tính, cập nhật một số thông tin, tìm theo tên hoặc mã | Luồng chuyển từ bài vừa tạo sang soạn kịch bản đầu tiên. Bộ lọc và phân trang khi số bài tăng |
| Tạo kịch bản | API `POST /exercises/{exercise_id}/scripts` nhận nội dung hoàn chỉnh và có thể lưu bản do giảng viên viết | Web hiện cần ID phiên bản để mở trình soạn. Thay đổi đang soạn nằm trong bộ nhớ của trang và chỉ lưu thành phiên bản khi dữ liệu hợp lệ |
| Soạn nội dung | Nhóm bước theo trang tính, thêm/sửa/xóa/đổi thứ tự bước, gợi ý bốn cấp, chuỗi thao tác, phản hồi và tín hiệu | Biểu mẫu cho nhiều điều kiện và trường chuyên biệt, chỉnh tham chiếu nguồn, thao tác cấu trúc và chọn thành phần Excel. Một số trường hiện vẫn cần sửa JSON |
| Kiểm thử và phát hành | Tự kiểm trên hai workbook, chấm thử file bài làm, chạy thử nháp trên Desktop, duyệt và phát hành theo phiên bản | Phân biệt điều kiện chấm trên file và điều kiện cần Excel thật. Liên kết lỗi đến trường soạn. Kiểm thử đầu cuối khi AI bị vô hiệu hóa |
| Danh mục | Danh sách gợi ý lệnh trong Web, danh mục Ribbon đã khảo sát và bộ kiểm chứng trong `excel_core` | Một nguồn dữ liệu dùng chung cho bộ chọn và Desktop, chỉ rõ độ phủ của biểu mẫu và cấu hình Excel đã chạy thử |

## 3. Luồng nghiệp vụ và dữ liệu

### Tạo bài và soạn kịch bản đầu tiên

1. Tại **Bài tập → Tạo bài**, nhập mã, tên, yêu cầu, kỹ năng và tải file đề/đáp án. Đọc tên trang tính từ workbook, kiểm tra tệp và hiển thị trang mở đầu cùng các khác biệt về bố cục cần lưu ý. Nếu tải tệp thất bại, giữ nội dung form để tải lại.
2. Sau khi tạo bài, hiện **Soạn thủ công** ngay cả khi bài chưa có phiên bản. Cho bắt đầu trống, dùng mẫu theo dạng bài hoặc sao chép từ một phiên bản đã có. Khi tính năng AI được triển khai lại, lỗi hết hạn mức trên luồng AI dẫn về nút **Soạn thủ công** của cùng bài.
3. Giữ bố cục editor hiện tại. Giảng viên chọn trang tính hoặc nhóm, thêm bước và chỉnh **Nội dung → Hướng dẫn → Kiểm chứng → Phản hồi**. Các phần toàn bài gồm mục tiêu, bảo vệ dữ liệu gốc, tiêu chí hoàn thành và nguồn tham chiếu. Cung cấp mẫu sư phạm **Khởi động → Quan sát và giải thích → Thực hành có hướng dẫn → Tự làm và kiểm tra**, có thể chỉnh hoặc bỏ các bước mẫu tùy bài.
4. Khi sao chép từ bài khác, chọn lại trang tính và vùng ô, rồi rà tham chiếu đến file đáp án, nguồn và điều kiện. Mục nào chưa ánh xạ được thì đánh dấu ngay tại bước để giảng viên hoàn thiện.

### Lưu dở và tạo phiên bản

- **Bản đang soạn** được lưu trên Backend theo bài và người soạn, chấp nhận bước chưa hoàn chỉnh. Tự lưu theo khoảng trễ ngắn, có nút **Lưu ngay**, trạng thái **Đang lưu / Đã lưu / Chưa lưu**, và mở lại được sau khi đăng nhập. Backend kiểm tra kiểu và giới hạn dữ liệu, quyền truy cập và bài sở hữu ngay lúc lưu dở.
- Đề xuất dùng tài nguyên bản đang soạn riêng, với số lần cập nhật hoặc `ETag` để phát hiện hai tab cùng sửa. Khi có xung đột, giữ bản đang nhập và cho tải bản mới hoặc lưu thành bản sao. Thao tác tạo và lưu lại sau lỗi mạng phải an toàn khi gửi lặp.
- **Lưu thành phiên bản nháp** chạy kiểm tra lược đồ và tham chiếu chéo bằng `excel_core`, dùng đường lưu phiên bản hiện có và đính kèm báo cáo tự kiểm. Phiên bản nháp đủ cấu trúc vẫn có thể còn lỗi tự kiểm để giảng viên chạy thử và sửa. Giữ quan hệ với phiên bản gốc khi chỉnh một phiên bản của cùng bài.
- Báo cáo tự kiểm và kết quả chạy thử phải gắn với phiên bản và đúng cặp file đề/đáp án. Tính năng thay file sau khi đã phát hành cần phiên bản hóa workbook trước khi mở trên admin. Báo cáo của cặp file cũ không dùng làm kết quả cho cặp file mới.

| Phần kỹ thuật | Hướng triển khai |
|---|---|
| Web | Mở editor theo bài cho bản đang soạn, theo phiên bản cho lịch sử và duyệt. Dùng chung các biểu mẫu. Hiển thị riêng nút **Lưu bản đang soạn** và **Lưu thành phiên bản nháp** |
| Backend | Tài nguyên bản đang soạn gồm ID, bài tập, người soạn, phiên bản gốc nếu có, nội dung đang nhập, số lần cập nhật và thời điểm lưu. Dùng endpoint hiện có cho việc tạo phiên bản hợp lệ và các thao tác duyệt/phát hành |
| Hợp đồng dữ liệu | Lược đồ v1 áp dụng khi tạo phiên bản chạy được. Kiểu dữ liệu của bản đang soạn cho phép trạng thái chưa đủ bước hoặc tham số. Mọi API mới cập nhật trong OpenAPI và sinh lại kiểu cho Web |
| Excel Desktop | Tiếp tục dùng gói chạy thử của phiên bản đã lưu. Bổ sung kết quả kiểm thử theo phiên bản và khả năng nhận diện lệnh qua luồng quan sát Excel hiện có |
| Phụ thuộc AI | API thủ công khởi động được khi thiếu cấu hình LLM. Tự kiểm, chấm thử, mẫu và diff dùng xử lý tất định. Giáo trình có thể gắn hoặc trích dẫn thủ công trong khi chỉ mục chưa sẵn sàng. Khi luồng AI hết hạn mức, nút soạn vẫn dùng được và bản đang nhập được giữ lại |

### Kiểm tra và phát hành

1. **Kiểm tra khi soạn** hiển thị lỗi tại trường, gồm trang tính sai, vùng ô sai, thiếu dữ liệu bắt buộc, tham chiếu bị mất và chuỗi thao tác thiếu điều kiện. Nút **Đến chỗ lỗi** mở đúng trang tính, bước và biểu mẫu.
2. **Tự kiểm trên file** dùng bộ kiểm tra hiện có. Với bước thực hành, điều kiện chính phải đạt trên đáp án hoặc trạng thái mong đợi tại bước và phân biệt được với trạng thái trước đó. Điều kiện bảo vệ dữ liệu phải đạt ở cả đề và đáp án. Hiển thị rõ thay đổi trong diff chưa được kiểm chứng để giảng viên rà lại.
3. **Chấm thử** dùng file bài làm đúng và file có lỗi cố ý. **Chạy thử trên Excel** kiểm tra chuỗi Ribbon, menu con, câu hỏi nhập trực tiếp và sự kiện chỉ Desktop đọc được. Báo cáo ghi rõ kết quả **Đạt / Chưa đạt / Cần kiểm trên Excel / Không đủ dữ liệu để kiểm**. Với điều kiện chỉ kiểm được trên Desktop, đề xuất ghi kết quả chạy thử cho đúng phiên bản trước khi phát hành. Tình trạng thiếu dữ liệu được xử lý theo nguyên nhân tại trường.
4. Giữ luồng **Gửi duyệt → Duyệt → Phát hành** và áp dụng kiểm tra trạng thái, quyền tại Backend. Phát hành bản mới qua cơ chế hiện có, đối chiếu kịch bản và file đề phát cho học viên theo cùng phiên bản. Học viên nhận bản đã phát hành qua luồng giao bài. Khi nội dung đổi, tạo phiên bản mới để sửa, chạy thử và duyệt lại.

## 4. Danh mục và biểu mẫu cho nhiều dạng bài

| Danh mục | Nguồn dữ liệu và cách mở rộng | Cách hiển thị trong editor |
|---|---|---|
| Loại thao tác, tham số kiểm chứng | Lấy kiểu, trường bắt buộc và giá trị hợp lệ từ lược đồ kịch bản. Đối chiếu các loại kiểm chứng với bộ đăng ký trong `excel_core` và khả năng chấm trên file hoặc Desktop. CI so sánh lược đồ, bộ chấm và độ phủ biểu mẫu | Tìm theo tên tiếng Việt, nhóm theo dạng bài. Chọn loại để hiện đúng trường, giá trị ví dụ và phạm vi áp dụng. Bộ chọn toàn bài chỉ hiện loại hợp lệ cho phạm vi đó |
| Trang tính, vùng ô và vùng dữ liệu nguồn | Lấy từ workbook đang gắn với bài. Hỗ trợ chọn vùng trên lưới và nhập A1 khi cần | Hiện tên sheet, vai trò vùng và nút xem trên file đề/đáp án. Báo tại chỗ nếu vùng hoặc sheet không dùng được |
| Ribbon, menu, hộp thoại Excel | Nhập file danh mục Microsoft có phiên bản, đối chiếu danh mục đã khảo sát trong repo. Bổ sung đường dẫn menu, mã điều khiển và tên theo ngôn ngữ từ Windows UI Automation trong chế độ ghi nhận của giảng viên | Tìm theo tiếng Việt có dấu hoặc không dấu, tiếng Anh và mã. Lọc theo thẻ, nhóm, loại điều khiển. Hiện đường dẫn và mức đã kiểm chứng theo bản Excel. Có ô nhập mã khi chưa tìm được |
| Mẫu kịch bản và gợi ý từ diff | Mẫu dùng cấu trúc chung của kịch bản. Gợi ý dựa trên chênh lệch đề/đáp án bằng `excel_core`, gắn vùng, loại thay đổi và nguồn tham chiếu | Giảng viên chọn mục áp dụng và sửa yêu cầu, thứ tự, gợi ý, điều kiện. Với bài cần đúng công thức hoặc thao tác, giảng viên chỉ định phương pháp và bộ chấm kiểm riêng |

Danh mục Ribbon bao phủ mã nhập được từ nguồn Microsoft. Một lệnh chỉ được gắn **Đã kiểm chứng** khi Desktop định vị đúng trong ngữ cảnh và cấu hình Excel đã thử. Với mục chưa có trong danh mục, giảng viên có thể nhập mã hoặc dùng hướng dẫn bằng chữ và vùng ô khi cách dạy cho phép. Mục nào bắt buộc định vị chính xác được đưa vào ca chạy thử. Tham khảo [danh mục Excel của Microsoft](https://github.com/OfficeDev/office-fluent-ui-command-identifiers/blob/main/Microsoft%20365/Current%20Channel/excelcontrols.xlsx) và [khảo sát Ribbon trong repo](../../spikes/t2-4-uia-ribbon/danh-muc-idmso.md).

Đợt đầu bao phủ toàn bộ 26 loại kiểm chứng của bước đang có trong v1, gồm cả tham số tùy chọn hợp lệ và điều kiện toàn bài. Mỗi dạng bài mới vượt khả năng hiện tại phải đi qua chuỗi **xác định cách đọc trạng thái → thêm kiểm chứng → thêm vào lược đồ và biểu mẫu → kiểm thử trên file và Excel phù hợp**. Ví dụ, nhu cầu chấm PivotTable, Data Validation hoặc sắp xếp nhiều khóa phải được khảo sát riêng trước khi công bố hỗ trợ. Bước **Quan sát** hoặc **Câu hỏi** có tiêu chí học tập riêng. Các bước đòi hỏi kết quả Excel cần điều kiện kiểm chứng kết quả đó.

## 5. Web quản trị khi có nhiều bài

- **Danh sách bài tập** hỗ trợ tìm theo tên và mã, lọc theo kỹ năng/dạng bài, trạng thái soạn/duyệt/phát hành và lớp được giao nếu người dùng có quyền. Phân trang và sắp xếp ở Backend. Hiện phiên bản đang phát hành, phiên bản nháp mới nhất và ngày cập nhật để giảng viên biết bản nào đang được dùng.
- **Trang chi tiết bài** tập trung file đề/đáp án, kịch bản đang soạn, lịch sử phiên bản, báo cáo kiểm thử và lớp được giao. Cho mở lại bản đang soạn, sao chép và so sánh phiên bản, xem góp ý, xuất/nhập kịch bản có kiểm tra lược đồ. Nhập kịch bản vào bài khác phải xác nhận lại tham chiếu workbook.
- **Quản lý danh mục và mẫu** cho người có quyền cập nhật tên, từ khóa, phân nhóm, mẫu và dữ liệu lệnh đã ghi nhận. Mẫu có phiên bản. Khi áp dụng mẫu, tạo bản sao để giảng viên sửa. Danh mục điều kiện mới phải đi cùng hỗ trợ trong bộ chấm.
- **Quyền và lịch sử** giữ quyền giảng viên/quản trị theo mô hình hiện có và kiểm tra ở API. Ghi người thực hiện và thời điểm đối với sửa bài, duyệt, phát hành và lưu trữ. Bài đã có phiên học có thể được lưu trữ khỏi danh sách mặc định theo chính sách quản trị, đồng thời giữ lịch sử và dữ liệu của các phiên đó.

## 6. Thứ tự triển khai

Các dòng dưới đây là nhóm bàn giao. Khi mở việc, tách mỗi đầu việc kỹ thuật thành issue 1–3 ngày theo quy ước dự án. Trạng thái theo dõi tại [kế hoạch chung](ke-hoach-trien-khai.md).

| Task | Việc cần triển khai | Bàn giao và tiêu chí đạt |
|---|---|---|
| **T6.8 — Luồng thủ công đầu tiên** | (1) Thêm điểm vào cho bài chưa có phiên bản và cho bài đã có bản. (2) Thêm lưu dở phía Backend, kiểm tra quyền, đồng bộ hai tab. (3) Dùng chung editor và API lưu phiên bản, xử lý lỗi mạng và chuyển sang soạn từ lỗi hạn mức khi có luồng AI. (4) Cho tạo trống và lưu phiên bản với một dạng bài cơ bản | Giảng viên tạo từ bài trống, lưu dở, tải lại, hoàn thiện và chạy thử một bài hai trang tính bằng Web và Desktop. Môi trường kiểm thử không có cấu hình LLM |
| **T6.9 — Hoàn thiện trình soạn và kiểm chứng** | (1) Lập bảng đối chiếu trường lược đồ với biểu mẫu. (2) Hoàn thiện các biểu mẫu theo nhóm dữ liệu, công thức, định dạng, cấu trúc, lọc/sắp xếp, trang in, biểu đồ và tương tác. (3) Bổ sung thao tác cấu trúc, điều kiện toàn bài, tham chiếu, tiêu chí hoàn thành và chọn vùng trên lưới. (4) Hiển thị lỗi tại trường và kết quả tự kiểm | Mọi loại và tham số trong phạm vi v1 tạo, sửa, lưu và mở lại được từ biểu mẫu. CI bắt được loại hoặc trường mới chưa có hỗ trợ. Bài cấu trúc kiểm đúng theo từng trạng thái |
| **T6.10 — Danh mục lệnh Excel** | (1) Viết công cụ nhập danh mục Microsoft và chuẩn hóa nguồn, mã, thẻ, nhóm, menu cha. (2) Thay danh sách gợi ý bằng bộ chọn có tìm kiếm và lọc. (3) Dùng chung dữ liệu nhận diện với Desktop. (4) Bổ sung ghi nhận bằng UI Automation và kết quả kiểm thử theo phiên bản/ngôn ngữ | Tìm được cùng mục bằng tiếng Việt, tiếng Anh hoặc mã. Chọn từ Web rồi Desktop khoanh đúng nút **Gộp và căn giữa**, mục con **Bỏ gộp ô** và ít nhất một menu/hộp thoại khác theo ma trận |
| **T6.11 — Mẫu và gợi ý từ workbook** | (1) Tạo mẫu theo nhóm kỹ năng và mẫu quy trình nhiều bước. (2) Sao chép và kiểm tra ánh xạ trang tính/vùng/tham chiếu. (3) Gợi ý vùng và điều kiện từ diff. (4) Nhập/xuất kịch bản và hiển thị lỗi tại trường khi nhập | Tạo được bài từ mẫu và từ diff khi LLM bị tắt. Áp dụng mẫu không làm hỏng bài nguồn. Vùng, phương pháp và thứ tự do giảng viên xác nhận |
| **T6.12 — Quản trị danh sách và lịch sử** | (1) Phân trang, tìm kiếm, lọc trạng thái và kỹ năng. (2) Hoàn thiện quản lý mẫu/danh mục, trạng thái lưu trữ và lịch sử thao tác. (3) Hoàn thiện kết quả kiểm thử gắn phiên bản/cặp workbook và màn hình duyệt | Admin tìm được đúng bài, bản nháp và bản đang phát hành trong bộ dữ liệu thử lớn. Người sai quyền không thay đổi được nội dung, danh mục hoặc trạng thái |
| **T8.6 — Nghiệm thu đầu cuối thủ công** | (1) Chạy bộ ca đại diện ở mục 7. (2) Mô phỏng thiếu khóa, hết hạn mức, lỗi mạng và xung đột hai tab. (3) Kiểm tra phát hành, giao bài, mở trên Desktop và tiến độ khi luồng học viên sẵn sàng | Từng dạng bài đã cam kết có bài được soạn hoàn toàn bằng biểu mẫu và có bằng chứng chấm đúng/sai. Luồng thủ công gọi LLM **0 lần** |

**Thứ tự ưu tiên:** bắt đầu T6.8. T6.9 và T6.10 có thể triển khai song song sau khi thống nhất dữ liệu của editor. T6.11 và T6.12 dựa trên luồng soạn/lưu đã chạy được. Chạy thử với giảng viên ngay sau T6.8 và nghiệm thu chính thức ở T8.6 khi luồng Desktop học viên sẵn sàng.

### Đối chiếu lược đồ v1 với trình soạn (T6.9)

| Trường v1 | Vị trí soạn | Cách kiểm |
|---|---|---|
| `exercise`, `meta.notes` | **Tổng quan và kiểm tra** có tên, mô tả, trang tính mở đầu, kỹ năng và ghi chú | Mã bài, phiên bản và nguồn tạo do hệ thống quản lý |
| `sheet_groups`, `steps` | **Quy trình** tạo nhóm khi thêm bước trên trang tính, đổi thứ tự trong nhóm và xóa bước | Đồng bộ thứ tự mã bước và các tiêu chí khi sửa mã hoặc xóa bước |
| `steps[].targets`, `skills`, `reference_ids` | **Nội dung** có vùng ô, thành phần Excel, kỹ năng và nguồn của bước | Chọn hai góc trên lưới để lấy địa chỉ. Thành phần Excel nhận mã điều khiển |
| `steps[].guide`, `hints` | **Hướng dẫn** có chuỗi thao tác, bốn cấp gợi ý, vùng hoặc nút cần khoanh và nguồn của từng cấp | Kiểm thứ tự thao tác chọn, đối chiếu vị trí khoanh với vùng và thành phần của bước |
| `steps[].checks`, `global_checks` | **Kiểm chứng** và **Điều kiện toàn bài** hiển thị biểu mẫu theo loại | Web đối chiếu danh sách 26 loại, 2 loại dùng toàn bài và các tham số với lược đồ trong bộ kiểm thử. Kết quả tự kiểm có trạng thái trên file và trạng thái cần phiên Excel |
| `steps[].operation` | **Kiểm chứng → Thao tác thay đổi cấu trúc** có ẩn, hiện, chèn, xóa và đổi kích thước | Mô phỏng theo trang tính của vùng thao tác chính. Tự kiểm điều kiện trước và sau thao tác |
| `steps[].feedback`, `signals` | **Phản hồi** có lời nhắc theo mã lỗi và thời điểm gợi ý | Đối chiếu mã lỗi với điều kiện có thể phát sinh mã đó |
| `references`, `completion` | **Nguồn trích dẫn** và **Màn hình hoàn thành** | Đổi mã hoặc xóa nguồn cập nhật các bước và gợi ý đang dùng nguồn. Tiêu chí chọn bước theo tên |

### Nguồn kịch bản trong trình soạn (T6.11)

- **Dùng mẫu** thêm bước vào nhóm trang tính đã chọn. Mẫu có quy trình bốn bước, nhập dữ liệu, viết công thức, định dạng số, gộp ô và lọc. Giảng viên chọn vùng trước khi thêm rồi sửa nội dung trên biểu mẫu.
- **Gợi ý từ đề và đáp án** dùng diff của `excel_core`. Một điều kiện được đề xuất khi khớp lược đồ, đạt trên đáp án và chưa đạt trên đề. Với trang có chèn hoặc xóa làm đổi tọa độ, giảng viên đặt điều kiện và thứ tự theo trạng thái trung gian. Giảng viên chọn từng thay đổi để thêm vào bản đang soạn.
- **Sao chép phiên bản** và **Nhập JSON** dùng cùng màn hình xem trước. Backend kiểm địa chỉ, trang tính và vùng dữ liệu của bài đích. Vùng ngoài phần đã dùng cần xác nhận vì có thể là ô trống hợp lệ. Giảng viên có thể đổi trang tính và địa chỉ theo từng trường, kiểm lại, rồi áp dụng vào bản đang soạn. Phần chữ, nguồn trích dẫn và tiêu chí cần rà theo bài đích.
- **Xuất JSON** tải nội dung hiện tại của trình soạn, gồm cả thay đổi chưa lưu. Kịch bản nguồn và các phiên bản đã lưu vẫn có lịch sử riêng. Gửi duyệt tiếp tục dùng báo cáo tự kiểm của phiên bản được lưu.

## 7. Ma trận nghiệm thu

| Nhóm bài | Ca đại diện | Bằng chứng cần có |
|---|---|---|
| Địa chỉ ô và nhiều trang tính | Bài 07, câu hỏi Hộp Tên, gộp/bỏ gộp, bài trên Bài 01 và Bài 02 | Chuyển đúng sheet, chỉ đúng ô rồi đúng menu, trả lời đúng/sai có phản hồi và lưu đúng thứ tự |
| Nhập liệu và định dạng | Bài 09 hoặc dữ liệu thử tương đương, giá trị, số, ngày, phần trăm, font, màu và viền | File đúng đạt. File có đúng số nhưng lưu dạng chữ hoặc định dạng sai bị chỉ rõ nguyên nhân |
| Công thức | Bài 22 và dữ liệu thử cho hàm điều kiện, tra cứu, xử lý văn bản, ngày | Công thức đạt theo yêu cầu. Nhập cứng kết quả hoặc dùng sai hàm bị báo khi đề yêu cầu phương pháp. Chấp nhận phương pháp khác khi tiêu chí chỉ là kết quả |
| Cấu trúc trang tính | Bài 06 hoặc dữ liệu thử cho quy trình ẩn/hiện, chèn/xóa, kích thước | Chấm đúng trạng thái trung gian, vùng ô và kết quả sau từng bước. Thử sai thứ tự và làm mất vùng chọn |
| Sắp xếp và lọc | Dữ liệu thử có cột khóa, tiêu chí lọc và dữ liệu cần bảo vệ | Chấm đúng hàng hiển thị và thứ tự. Phân biệt lọc đúng với xóa mất dòng |
| Trang in và PDF | Dữ liệu thử cho thiết lập vùng in, hướng giấy, tỷ lệ và bước in PDF | Chấm trên file cho thiết lập trang in. Chạy Excel thật để kiểm chứng sự kiện in PDF và ghi kết quả riêng |
| Biểu đồ | Biểu đồ theo vùng dữ liệu, loại và tiêu đề | Phát hiện sai loại biểu đồ, thiếu tiêu đề hoặc chọn sai vùng nguồn |
| Quan sát và tương tác | Bước xác nhận quan sát và câu hỏi trả lời trực tiếp | Quan sát hoàn tất theo xác nhận. Câu hỏi có ca đúng, sai và sửa lại trên Desktop |

Bộ kiểm thử chung cần thêm các tình huống **bài chưa có phiên bản**, **mở lại bản đang soạn trên trình duyệt khác**, **mất mạng lúc lưu**, **hai tab cùng sửa**, **điều kiện sai ở bản dự định phát hành**, **nhập kịch bản thuộc workbook khác** và **người không có quyền gọi API**. Với lỗi hạn mức, dùng nhà cung cấp giả lập trả lỗi để kiểm tra chuyển sang Web thủ công, giữ được nội dung đang nhập và đo số lần gọi LLM của luồng thủ công. Mỗi bộ dữ liệu thử đưa vào repo public phải được phép công khai hoặc do nhóm tự tạo.

**Điều kiện hoàn thành:** một giảng viên tạo, lưu dở, mở lại, hoàn thiện, tự kiểm, chạy thử và đưa bài tới phát hành từ giao diện, với AI bị vô hiệu hóa và số lần gọi LLM bằng 0. Mỗi nhóm bài trong ma trận có ít nhất một ca đúng và một ca sai tương ứng. Với bước chỉ kiểm được trên Desktop, bằng chứng phải đến từ Excel thật. Luồng giao bài và học viên thực hành được xác nhận trong nghiệm thu đầu cuối.

## 8. Việc mở đầu cho T6.8

1. Dùng dữ liệu thử hai trang tính tương đương Bài 07 làm ca đầu tiên. Tạo bài trống qua Web, với hai workbook do nhóm tự tạo hoặc đã được phép dùng trong kiểm thử.
2. Thêm điểm vào **Soạn thủ công** ngay tại trang bài tập và mở được editor với bản đang soạn chưa có bước. Tạo một bước nhập dữ liệu và một bước trả lời câu hỏi từ biểu mẫu.
3. Chốt hợp đồng lưu dở và quyền truy cập. Kiểm thử tải lại trang, đăng nhập lại, lần lưu bị gửi lặp và hai tab cùng cập nhật. Sau đó chuyển bản đang soạn thành phiên bản nháp qua đường lưu hiện có.
4. Tắt cấu hình LLM của môi trường thử, chạy tự kiểm, chạy bản nháp trên Excel và đi qua luồng duyệt/phát hành trên dữ liệu kiểm thử. Ghi lại các chỗ còn cần nhập JSON để làm danh sách bàn giao của T6.9.

Thiết kế cần đối chiếu khi triển khai gồm [lược đồ kịch bản](../thiet-ke/luoc-do-kich-ban.md), [danh mục điều kiện](../thiet-ke/danh-muc-dieu-kien.md), [mô hình CSDL](../thiet-ke/csdl.md) và [OpenAPI](../thiet-ke/openapi.yaml).
