# apps/desktop — Gia sư trên Windows (Python + PyQt6)

Bộ giám sát Excel (COM, Win32 API, UI Automation), Teaching Agent chạy theo kịch bản đã duyệt, cửa sổ gia sư, mascot, overlay hướng dẫn. Desktop **không gọi AI**.

- **Package:** `tutor_desktop` (trong `src/`). Cấu trúc và trách nhiệm từng thư mục: [cấu trúc thư mục](../../docs/quy-uoc/cau-truc-thu-muc.md#appsdesktopsrctutor_desktop)
- **Được xây dựng ở:** GĐ7 (T7.1 – T7.10). Đóng gói `.exe`, phát hành và tự cập nhật: [packaging/README.md](packaging/README.md) (T7.10)
- **Cài môi trường:** dùng chung `.venv` ở gốc repo, xem [README gốc](../../README.md#bắt-đầu)

## Chế độ chạy thử cho giảng viên (đã có)

Thử kịch bản AI sinh ngay trên Excel trước khi duyệt:

```powershell
# Backend phải đang chạy (.venv\Scripts\python -m tutor_backend serve)
.venv\Scripts\python -m tutor_desktop                  # đăng nhập, chọn bài và bản kịch bản
.venv\Scripts\python -m tutor_desktop --version <id>   # chạy thẳng một bản kịch bản theo id
```

1. Đăng nhập bằng tài khoản giảng viên (nhớ địa chỉ máy chủ và email).
2. App tải **bản sao mới** của file đề gốc, mở trong Excel đang chạy (chưa có Excel thì mở Excel), hiện cửa sổ gia sư bên phải màn hình.
   Khi mở, app bật lại cập nhật màn hình nếu phiên Excel đang tắt, hiện cửa sổ workbook bị ẩn hoặc thu nhỏ,
   đưa cửa sổ về màn hình đang dùng và yêu cầu Excel vẽ lại. App kiểm tra đúng cửa sổ file chạy thử đã được
   kích hoạt trước khi bắt đầu chấm và khoanh vùng; không sửa nội dung hay lưu đè file đề.
3. Làm bài như học viên. Cửa sổ gia sư:
   - hiện thẻ yêu cầu của bước, **tự chuyển bước** khi làm đúng;
   - hiện **phản hồi theo mã lỗi** khi làm sai (sau khi đã sửa trang tính);
   - **nhắc ngay** khi sửa dữ liệu gốc hoặc gõ đè công thức có sẵn (điều kiện toàn bài);
   - **Xin gợi ý** từng cấp; ở cấp 3 khoanh vùng ô (cam) và nút Ribbon trên Excel, nút chưa hiện thì chỉ vào thẻ chứa nút;
   - bước có **chuỗi thao tác** (kịch bản theo quy trình): dẫn từng chỗ một — khoanh tiêu đề cột cần chọn, chọn
     đúng rồi mới chỉ nút Format, mở menu rồi mới chỉ mục Hide & Unhide, Unhide Columns…; bỏ chọn hay đóng menu
     thì quay lại chỗ đó; bấm nhầm lệnh (ẩn nhầm cột…) thì báo chỗ sai, nhắc Ctrl+Z; hoàn tác về trước một
     bước đã qua thì lùi về bước đó;
   - tự khoanh vùng làm bài (xanh dương) và dữ liệu nguồn (xanh lá, nét đứt) ngay khi hiện lời hướng dẫn;
     nếu vùng nằm ngoài khung nhìn, Excel cuộn một lần tới vùng đó. Gia sư nhắc mở đúng trang tính khi cần;
   - dùng **Về vùng đang hướng dẫn** để trở lại vùng của bước sau khi cuộn đi nơi khác, hoặc bỏ chọn
     **Tự khoanh vùng trên Excel** để chỉ hiện khung khi xin gợi ý chỉ vị trí;
   - "Xem chi tiết điều kiện kiểm" để xem điều kiện nào chưa đạt, mã lỗi, ô nào.

App chỉ đọc Excel (không ghi vào file, không đóng Excel). Định dạng ô không phát sự kiện nên app đọc lại mỗi 1,5 giây khi Excel không bận; khung chỉ dẫn cập nhật mỗi 0,3 giây và chỉ hiện khi Excel (hoặc cửa sổ gia sư) ở trước.

Trang soạn Web hiện chỉ giữ sơ đồ, thêm bước, đổi thứ tự và lưu. Các khu vực cấu hình điều kiện,
gợi ý và công cụ chạy thử đã được gỡ để xây dựng lại. Desktop vẫn đọc và chạy các kịch bản đã lưu.

**Chưa có (làm tiếp ở GĐ7):** chế độ học viên tự nhận bài theo mã nhúng trong file (T7.4), gợi ý tự đưa theo tín hiệu và luật thích ứng (T7.5), mascot (T7.8), nhật ký và đồng bộ tiến độ (T7.9).

## Ghi thao tác để soạn bước (T6.13)

Soạn quy trình bằng cách làm mẫu trên file đề thay vì khai báo từng khối trên Web. Trên trang soạn của Web,
bấm **Ghi thao tác trên Excel** để lấy lệnh (cần id bài tập):

```powershell
.venv\Scripts\python -m tutor_desktop --record <id-bài-tập>
```

1. Đăng nhập bằng tài khoản giảng viên. App tải file đề gốc về thư mục `ghi-thao-tac` của app, mở một bản làm
   việc trong Excel và hiện cửa sổ ghi (luôn nằm trên).
2. Làm bước đầu tiên bằng chuột. Cửa sổ ghi hiện từng thao tác nhận ra:
   - bôi vùng, nhập/sửa ô, sao chép, chuyển và thêm trang tính: sự kiện COM của Excel (đúng thứ tự Excel làm);
   - bấm nút Ribbon, mục menu (cả menu chuột phải), tab và điều khiển trong hộp thoại: khi nút chuột trái
     được nhấn trên cửa sổ Excel, app đọc phần tử UIA dưới chuột rồi tra `ribbon_catalog.json`, `dialogs.json`;
     thứ chưa có trong danh mục vẫn hiện (ghi chú “không vào luồng dẫn”);
   - gộp cho dễ đọc: bôi lại vùng khác chỉ giữ vùng cuối, ô tự nhảy sau Enter khi đang nhập không thành thao
     tác chọn, nhập liền nhiều ô thành một vùng, bấm Cancel trong hộp thoại thì bỏ các thao tác trong hộp thoại đó.
   Bấm nhầm thì chọn thao tác rồi **Xóa thao tác đã chọn** (file không đổi theo: muốn bỏ thì Ctrl+Z trong Excel).
3. **Ghi nhận bước**: app lưu bản sao trạng thái file (`SaveCopyAs`) rồi dựng bước bằng
   `excel_core.authoring.record.build_steps`: khối Chọn vùng / Chức năng / Hộp thoại theo đúng thao tác; công
   thức gõ ở ô đầu rồi kéo sao chép thành khối Nhập công thức + Sao chép; Red Flag trước mỗi vùng mới:
   - đoạn có bấm công cụ: điều kiện **"đã làm đủ chuỗi thao tác"** (`actions_done`) — học viên chọn đúng vùng,
     bấm đúng công cụ theo đúng thứ tự đã ghi là qua, không so kết quả định dạng với file;
   - đoạn gõ dữ liệu, công thức: kiểm giá trị, công thức vừa gõ, ghi sẵn theo trạng thái làm mẫu (không so với
     file đáp án đã tải lên của bài);
   - cuối bước: Kiểm chứng "đã làm đủ cả chuỗi". Đoạn không làm gì kiểm được (chỉ chọn vùng) thì từ đó trở đi
     chỉ khoanh vùng, không dẫn (cửa sổ xem lại có ghi chú).
   Thêm trang tính rồi làm trên trang đó thành **hai bước**: bước thêm trang (nhóm trang mặc định của bài) và
   bước làm trên trang mới (nhóm trang mới, tên trang lấy theo tên đã đổi, không theo tên tạm Sheet1).
4. Xem lại từng bước: sửa tên bước, lời yêu cầu; xem các khối, số điều kiện, thay đổi chưa soạn được (chèn/xóa
   dòng cột…). **Lưu bước vào bản soạn**: app đọc bản đang soạn mới nhất, thêm các bước vào cuối nhóm trang tính
   của chúng trong một lần lưu (chưa có bản thì tạo mới), lưu qua `PUT /exercises/{id}/script-draft`. Bước sau
   so với trạng thái vừa lưu.
5. Ghi xong, trên Web bấm **Ghi xong: tải bản mới nhất** để thấy các bước mới; chỉnh tiếp hoặc “Soạn bằng AI”.

Khi dẫn (chạy thử, học viên), bước có `actions_done` được theo dõi bằng `agent/action_chain.py`: luồng giám sát
báo vùng chọn (SheetSelectionChange) và lần bấm đã nhận ra (cùng bộ nhận diện lúc ghi); chỗ đang dẫn là thao
tác kế tiếp của chuỗi. Chuỗi gãy (chọn sang vùng khác, bấm một lệnh khác giữa chừng) thì làm lại từ lần chọn
vùng của đoạn đó; bấm lại đúng công cụ vừa bấm, bấm thẻ Ribbon, bấm trong hộp thoại thì không tính là gãy.

Giới hạn: phím tắt (Ctrl+B, Ctrl+1…) và thao tác bằng bàn phím trên Ribbon không thành thao tác dẫn, và cũng
không được tính khi học viên làm theo chuỗi; thao tác cấu trúc (chèn/xóa dòng cột) chưa dựng thành khối Thao tác
cấu trúc.

## Bố cục

| Thư mục | Đã có |
|---|---|
| `api_client/client.py` | Đăng nhập, tự làm mới token, gói chạy thử, tải file đề gốc, đọc và lưu bản đang soạn |
| `monitor/excel_link.py` | Mở file trong Excel, đọc snapshot (`excel_core.readers.com_reader`), thử lại khi Excel bận, tọa độ ô (COM hoặc UIA tùy DPI) và nút Ribbon (UIA, `idMso`) |
| `monitor/watcher.py` | Luồng giám sát (QThread, COM STA): sự kiện SheetChange/in, đọc định kỳ, tính khung chỉ dẫn; giao diện nhận qua signal |
| `agent/preview_session.py` | Phiên chạy thử: bước hiện tại, chấm bằng `excel_core.checks`, tự chuyển bước, gợi ý từng cấp, phản hồi theo mã lỗi, báo lệch quy trình và lùi bước |
| `agent/guide.py` | Chuỗi thao tác của bước: vùng chọn phủ đúng cột/dòng chưa, đang dẫn ở chỗ nào |
| `monitor/action_recorder.py`, `monitor/click_probe.py` | Ghi thao tác để soạn bước (T6.13): luồng ghi sự kiện COM và chuột, nhận ra thứ vừa bấm qua UIA |
| `agent/record_draft.py` | Chèn bước vừa ghi vào bản đang soạn (mã khối, mã bước không trùng) |
| `ui/` | Đăng nhập, chọn kịch bản, cửa sổ gia sư, cửa sổ ghi thao tác, overlay mỗi màn hình một cửa sổ |

## Test

```powershell
.venv\Scripts\pytest apps/desktop                                  # không cần Excel (cửa sổ chạy offscreen)
$env:EXCEL_TESTS = "1"; .venv\Scripts\pytest apps/desktop -m excel  # cần Excel: phiên riêng, ẩn, tự đóng
```

Kiểm thử mở file có các ca cửa sổ bị ẩn, thu nhỏ, nằm ngoài màn hình và phiên Excel tắt cập nhật màn hình;
chạy trên bản sao các fixture tự soạn b09, b22 và bài quy trình b06, kiểm tra giữ nguyên vùng chọn và nội dung file.
