# apps/desktop — Gia sư trên Windows (Python + PyQt6)

Bộ giám sát Excel (COM, Win32 API, UI Automation), Teaching Agent chạy theo kịch bản đã duyệt, cửa sổ gia sư, mascot, overlay hướng dẫn. Desktop **không gọi AI**.

- **Package:** `tutor_desktop` (trong `src/`). Cấu trúc và trách nhiệm từng thư mục: [cấu trúc thư mục](../../docs/quy-uoc/cau-truc-thu-muc.md#appsdesktopsrctutor_desktop)
- **Được xây dựng ở:** GĐ7 (T7.1 – T7.10). Đóng gói `.exe`, phát hành và tự cập nhật: [packaging/README.md](packaging/README.md) (T7.10)
- **Cài môi trường:** dùng chung `.venv` ở gốc repo, xem [README gốc](../../README.md#bắt-đầu)

## Thư viện bài: mở app là học (không đăng nhập)

Học viên cài app (link tải và cách cài: [packaging/README.md](packaging/README.md#tải-và-cài-trên-máy-mới)), mở
lên là thấy **thư viện bài**: mỗi bài một thẻ có tên, số bước, nhóm kỹ năng, mô tả, các bước sẽ làm, nhãn *Đang
làm dở*, nút **Bắt đầu** / **Làm tiếp** / **Làm lại từ đầu**, ô tìm bài (gõ không dấu cũng được). Bấm Bắt đầu
thì Excel mở file bài làm và cửa sổ gia sư hướng dẫn từng bước; đóng cửa sổ gia sư thì quay lại thư viện.
Không cần tài khoản hay nhập địa chỉ máy chủ: thư viện là **mọi bài đang phát hành** trên Backend
(`GET /api/v1/library/catalog.json`, công khai; địa chỉ máy chủ gắn sẵn trong `tutor_desktop/server.py`).
Giảng viên phát hành bài trên Web là học viên thấy ở lần mở app hoặc bấm Tải lại sau đó, không cần cài lại.
Danh sách tải ở luồng riêng: máy chủ Render gói Free đang ngủ thì cửa sổ vẫn hiện, báo chờ tới khoảng 1 phút.
API này công khai: ai có địa chỉ máy chủ đều tải được file đề và kết quả mong đợi để chấm của bài đã phát hành.

| Trên máy học viên | Ở đâu |
|---|---|
| Danh sách bài lần gần nhất (dùng khi mất mạng) | `%LOCALAPPDATA%\Gia sư Excel\thu-vien\catalog.json` |
| Kịch bản đã tải (tên file có số bản, kiểm SHA-256) | `%LOCALAPPDATA%\Gia sư Excel\thu-vien\kich-ban\` |
| File đề gốc, bài làm | như phần dưới (`hoc-vien\de-goc\`, `Documents\Gia sư Excel\`) |

Đổi máy chủ (Backend riêng của phòng máy, chạy khi phát triển): biến `TUTOR_SERVER_URL`, ví dụ
`http://127.0.0.1:8000`. Đổi riêng nguồn thư viện: `TUTOR_LESSON_LIBRARY_URL` là địa chỉ web hoặc một thư mục chứa
`catalog.json` (thư mục `--out` của `export-lessons`, hay ổ mạng của phòng máy không ra Internet). Thư viện bài không ghi tiến độ, không chia nhóm thực nghiệm / đối chứng: khi chạy thực nghiệm, học viên
bấm **Đăng nhập** ở chân màn hình (giảng viên cũng vào chế độ chạy thử bằng nút này) để vào phần dưới.

## Học viên làm bài được giao (T7.4)

Từ thư viện bài, bấm **Đăng nhập** rồi:

1. **Đăng nhập** bằng tài khoản học viên. Ô *Máy chủ* là địa chỉ Backend do giảng viên cung cấp (máy khác trong
   mạng LAN: `http://<IP máy chạy Backend>:8000`, Backend chạy bằng `serve --host 0.0.0.0`). App nhớ máy chủ và
   email cho lần sau. Cùng màn hình này, tài khoản giảng viên vào chế độ chạy thử như cũ.
2. **Bài của tôi**: danh sách bài đã phát hành được giao cho lớp của học viên (`GET /desktop/assignments`), mỗi
   dòng có tên bài, mã bài, hạn nộp (quá hạn thì ghi rõ) và *đang làm dở* nếu đã mở trước đó. Nút **Bắt đầu
   làm bài** (bài đang làm dở: **Làm tiếp**), **Làm lại từ đầu**, **Tải lại danh sách**.
3. App tải file đề (đã nhúng mã bài) và kịch bản đang phát hành, mở file bài làm trong Excel và hiện cửa sổ gia
   sư như khi chạy thử, bỏ các công cụ của giảng viên (chi tiết điều kiện, bỏ qua bước, làm lại phiên).
   Học viên nhóm đối chứng (FR-D15) chỉ được mở file bài làm trong Excel, không có gia sư.

File trên máy học viên (`storage/learner_workspace.py`):

| File | Ở đâu |
|---|---|
| Bài làm | `Documents\Gia sư Excel\<mã bài>.xlsx`: làm dở thì lần sau mở tiếp. *Làm lại từ đầu* hoặc giảng viên phát hành bản mới thì bài cũ được cất thành `<mã bài>-cu-<thời điểm>.xlsx`, không xóa |
| File đề gốc từng bản phát hành | `%LOCALAPPDATA%\Gia sư Excel\hoc-vien\de-goc\` (trạng thái trước bước 1 cho kịch bản theo quy trình) |
| Kịch bản đã tải | `%LOCALAPPDATA%\Gia sư Excel\hoc-vien\kich-ban\<mã bài>.json`: hỏi lại máy chủ bằng ETag; mất mạng giữa chừng thì dùng bản này (FR-D03) |

**Chưa có:** gửi tiến độ và nhật ký về Backend (T7.9), tự nhận bài khi học viên tự mở file đề (phần còn lại của
T7.4), nhớ phiên đăng nhập (vẫn phải nhập mật khẩu mỗi lần).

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

**Chưa có (làm tiếp ở GĐ7):** tự nhận bài theo mã nhúng trong file khi học viên tự mở file (T7.4), gợi ý tự đưa theo tín hiệu và luật thích ứng (T7.5), mascot (T7.8), nhật ký và đồng bộ tiến độ (T7.9).

## Ghi thao tác để soạn bước (T6.13)

Soạn quy trình bằng cách làm mẫu trên file đề thay vì khai báo từng khối trên Web. Trên trang soạn của Web,
bấm **Ghi thao tác trên Excel** → **Mở ứng dụng để ghi thao tác**: trình duyệt mở app đã cài qua link
`giasuexcel://record/<id bài tập>` (bộ cài 0.5.0 trở lên đăng ký giao thức `giasuexcel` cho người dùng hiện
tại, gỡ app thì xóa; `tutor_desktop/app_link.py` chỉ nhận đúng `record`/`preview` kèm một UUID). Nút
**Chạy thử trên Desktop** dùng `giasuexcel://preview/<id bản kịch bản>`. Trong app, giảng viên bấm **Đăng
nhập** ở thư viện bài rồi chọn bài, bấm **Ghi thao tác để soạn bước** cũng vào được chế độ này (bài chưa có
kịch bản vẫn ghi được). Khi phát triển, chạy từ mã nguồn:

```powershell
.venv\Scripts\python -m tutor_desktop --record <id-bài-tập>
.venv\Scripts\python -m tutor_desktop giasuexcel://record/<id-bài-tập>   # như khi bấm nút trên Web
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
| `api_client/client.py` | Đăng nhập, tự làm mới token, gói chạy thử, tải file đề gốc, đọc và lưu bản đang soạn; bài được giao và kịch bản đang phát hành của học viên |
| `server.py` | Địa chỉ Backend gắn sẵn (Render), đổi bằng `TUTOR_SERVER_URL` |
| `app_link.py` | Đọc link `giasuexcel://record/<id>`, `giasuexcel://preview/<id>` từ nút trên Web |
| `lesson_library.py` | Thư viện bài không đăng nhập: đọc `catalog.json`, tải file của bài (kiểm SHA-256), dùng bản lưu khi mất mạng, tìm bài không dấu |
| `learner.py`, `storage/learner_workspace.py` | Học viên (T7.4): chuẩn bị bài được giao (đề, kịch bản, bài làm), lưu kịch bản để dùng khi mất mạng |
| `monitor/excel_link.py` | Mở file trong Excel, đọc snapshot (`excel_core.readers.com_reader`), thử lại khi Excel bận, tọa độ ô (COM hoặc UIA tùy DPI) và nút Ribbon (UIA, `idMso`) |
| `monitor/watcher.py` | Luồng giám sát (QThread, COM STA): sự kiện SheetChange/in, đọc định kỳ, tính khung chỉ dẫn; giao diện nhận qua signal |
| `agent/preview_session.py` | Phiên chạy thử: bước hiện tại, chấm bằng `excel_core.checks`, tự chuyển bước, gợi ý từng cấp, phản hồi theo mã lỗi, báo lệch quy trình và lùi bước |
| `agent/guide.py` | Chuỗi thao tác của bước: vùng chọn phủ đúng cột/dòng chưa, đang dẫn ở chỗ nào |
| `monitor/action_recorder.py`, `monitor/click_probe.py` | Ghi thao tác để soạn bước (T6.13): luồng ghi sự kiện COM và chuột, nhận ra thứ vừa bấm qua UIA |
| `agent/record_draft.py` | Chèn bước vừa ghi vào bản đang soạn (mã khối, mã bước không trùng) |
| `ui/` | Thư viện bài (thẻ bài), đăng nhập, Bài của tôi (học viên), chọn kịch bản, cửa sổ gia sư, cửa sổ ghi thao tác, overlay mỗi màn hình một cửa sổ |

## Test

```powershell
.venv\Scripts\pytest apps/desktop                                  # không cần Excel (cửa sổ chạy offscreen)
$env:EXCEL_TESTS = "1"; .venv\Scripts\pytest apps/desktop -m excel  # cần Excel: phiên riêng, ẩn, tự đóng
```

Kiểm thử mở file có các ca cửa sổ bị ẩn, thu nhỏ, nằm ngoài màn hình và phiên Excel tắt cập nhật màn hình;
chạy trên bản sao các fixture tự soạn b09, b22 và bài quy trình b06, kiểm tra giữ nguyên vùng chọn và nội dung file.
