# apps/web — Web quản trị (React + Vite + TypeScript)

Dành cho giảng viên và quản trị viên: quản lý bài tập, giáo trình, lớp học, tài khoản và trình soạn kịch bản gia sư Excel. Học viên không dùng Web (dùng ứng dụng Desktop).

- **Yêu cầu:** Node.js 22 LTS (≥ 22.22.2)
- **Gọi Backend qua:** `/api/v1` cùng máy chủ. Khi chạy dev, Vite chuyển tiếp `/api` sang Backend
  (mặc định `http://127.0.0.1:8000`, đổi bằng biến môi trường `TUTOR_BACKEND_URL`). Khi build để triển khai
  mà Web và Backend khác máy chủ thì đặt `VITE_API_BASE_URL`, ví dụ `https://api.trungtam.vn/api/v1`.

## Chạy thử trên máy

```powershell
# Cửa sổ 1: Backend (xem apps/backend/README.md: migrate, create-admin)
.venv\Scripts\python -m tutor_backend serve

# Cửa sổ 2: Web
cd apps\web
npm install          # lần đầu, hoặc khi package.json đổi
npm run dev          # mở http://localhost:5173
```

## Các trang

| Trang                                   | Ai dùng              | Việc                                                                                                            |
| --------------------------------------- | -------------------- | --------------------------------------------------------------------------------------------------------------- |
| Trang chủ `/`                           | Giảng viên, quản trị | Quy trình 5 bước chuẩn bị bài thực hành có gia sư và lối vào nhanh các trang                                    |
| Bài tập `/exercises`                    | Giảng viên           | Xem trạng thái kịch bản (chưa có bản / nháp / chờ duyệt / đã phát hành), tìm bài, tạo mới, mở chỗ làm tiếp      |
| Chi tiết bài `/exercises/{id}`          | Giảng viên           | Xem đề bài, giáo trình gắn kèm, lịch sử các bản kịch bản, so sánh hai bản, tải file đề cho học viên, giao lớp   |
| Soạn kịch bản `/exercises/{id}/compose` | Giảng viên           | Trình soạn 3 cột: soạn từng bước, gợi ý 4 cấp, phản hồi khi sai, cấu hình cả bài, kiểm trên đề/đáp án, chấm thử |
| Xem bản kịch bản `/scripts/{id}`        | Giảng viên           | Cùng bố cục 3 cột ở chế độ chỉ đọc: chạy thử trên Desktop, xem bằng chứng duyệt, gửi duyệt, duyệt, phát hành    |
| Giáo trình `/textbooks`                 | Giảng viên           | Tải PDF/DOCX, theo dõi lập chỉ mục, thử tìm đoạn trích                                                          |
| Lớp học `/classes`, `/classes/{id}`     | Quản trị, giảng viên | Quản lý lớp, chia học viên vào nhóm thực nghiệm / đối chứng, giao bài và đặt hạn                                |
| Tài khoản `/users`                      | Quản trị             | Lọc theo vai trò, thêm tài khoản, nhập danh sách từ CSV                                                         |

Tài khoản quản trị đầu tiên tạo bằng dòng lệnh (`python -m tutor_backend create-admin`), các tài khoản sau
tạo trên Web. Khi máy chủ ở chế độ ngủ (lần gọi đầu chờ quá 5 giây), `Loading` và trang đăng nhập tự hiện
thông báo khởi động.

## Bố cục trang soạn kịch bản (3 cột vừa khít màn hình)

Hai trang `/exercises/{id}/compose` (`AuthoringWorkspace`) và `/scripts/{id}` (`VersionWorkspace`) dùng
chung khung `StudioLayout` 100vh (ẩn thanh điều hướng chung, quay lại qua `← Bài tập`):

- **Thanh trên (`EditorTopbar`):** đường dẫn quay lại, tên bài, trạng thái lưu, Hoàn tác/Làm lại (`Ctrl+Z`/`Ctrl+Y`), nút `N lỗi cần sửa` (`ProblemsPopover` kèm `Đến chỗ sửa`), nút phụ (`Kiểm tra` / `Chạy thử trên Desktop` / `Sửa bản này`), đúng một nút chính (`Lưu thành bản kịch bản` hoặc bước kế tiếp của vòng đời duyệt), menu `⋯` (lưu mẫu, nhập/xuất tệp kịch bản, bỏ bản đang soạn) và thanh tiến trình 5 chặng (`ProgressSteps`).
- **Cột trái (`StepSidebar`, 260px; <900px thành ngăn kéo):** danh sách bước gom theo nhóm trang tính (kéo thả, `Alt+↑/↓`, `Delete`, menu `⋯`), nút `Thêm bước ▾` (bước trống, ghi thao tác trên Excel, gợi ý từ đề/đáp án, soạn bằng AI khi máy chủ có cấu hình, dùng mẫu), cùng lối vào **Cả bài**, **Chấm thử** / **Chạy thử** và **Bằng chứng duyệt**.
- **Cột giữa (≤760px, cuộn độc lập):**
  - Khi chọn một bước: 4 thẻ giữ trạng thái (`Nội dung` gồm danh sách khối `StepBlocksList`, `Gợi ý` 4 cấp `HintsEditor`, `Phản hồi khi sai` `FeedbackEditor`, `Khác` gồm `SignalsEditor` + `StepSkillsEditor`).
  - Khi chọn **Cả bài**: 4 thẻ (`Tổng quan`, `Điều kiện toàn bài`, `Nguồn trích dẫn`, `Màn hình hoàn thành`).
  - Khi chọn **Chấm thử**: 2 thẻ (`Kiểm trên đề & đáp án` `SelfCheckPanel` và `Chấm thử file bài làm` `TryOutPanel`).
- **Cột phải (`NodeConfigPanel`, 400px; <1280px thành `Drawer`, có chế độ Mở rộng 720px):** biểu mẫu 1 cột của khối đang chọn trong thẻ `Nội dung`, gom mục tùy chọn vào `Tùy chọn nâng cao` và tự mở rộng khi duyệt nút lệnh Excel, chọn vùng trên lưới xem trước (`SheetPicker`) hoặc lấy tiêu chí từ đáp án.

## Thư mục `src/` và `src/components/`

```
src/
├─ app/           định tuyến (routes.tsx), khung chung (Layout.tsx), HomePage, NotFoundPage, styles.css (--color-*)
├─ api/           client gọi Backend (tự gắn và làm mới token), lỗi problem+json, kiểu sinh từ OpenAPI
├─ components/    thành phần giao diện dùng chung (chuẩn ARIA, bàn phím, dùng biến --color-*)
│  ├─ Tabs.tsx, Menu.tsx, Accordion.tsx, Drawer.tsx, SegmentedControl.tsx
│  ├─ EmptyState.tsx, HelpTip.tsx, ProgressSteps.tsx, ui.css
│  ├─ Modal.tsx, ConfirmDialog.tsx, dialogStack.ts
│  ├─ Field.tsx, Alert.tsx, ErrorAlert.tsx, Loading.tsx, PageHeader.tsx, ScriptStatusBadge.tsx
├─ features/      mỗi tính năng một thư mục: auth/, materials/, accounts/, publishing/, script-editor/
├─ lib/           tiện ích dùng chung (a1, download, format, password, scriptLabels, text, xlsxSheets)
└─ test/          Backend giả (fakeApi.ts), dữ liệu mẫu (fixtures.ts) và hàm dựng ứng dụng (renderApp.tsx)
```

## Lệnh chạy và kiểm thử

| Lệnh                              | Việc                                                                                                                          |
| --------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `npm run dev`                     | Chạy dev, tự tải lại khi sửa code                                                                                             |
| `npm run build`                   | Kiểm kiểu rồi build ra `dist/` (file tĩnh, đặt sau reverse proxy cùng Backend)                                                |
| `npm test`                        | Chạy toàn bộ test đơn vị (Vitest + Testing Library, Backend giả trong `src/test/fakeApi.ts`)                                  |
| `npm run e2e`                     | Kiểm thử đầu cuối (Playwright): tự chạy Backend thật trên SQLite tạm + Web dev; lần đầu cài `npx playwright install chromium` |
| `npm run lint` · `npm run format` | ESLint · Prettier                                                                                                             |
| `npm run typecheck`               | Kiểm kiểu TypeScript (`tsc -b`)                                                                                               |
| `npm run gen:api`                 | Sinh lại `src/api/schema.d.ts` từ `docs/thiet-ke/openapi.yaml`                                                                |
| `npm run check:api`               | Báo lỗi nếu `schema.d.ts` cũ hơn đặc tả (CI chạy)                                                                             |

**Kiểu dữ liệu API không gõ tay** (quy tắc code mục 3): sửa `docs/thiet-ke/openapi.yaml` (và Backend), chạy
`npm run gen:api`, commit cả hai. Tên ngắn cho các kiểu hay dùng ở `src/api/types.ts`. Lược đồ kịch bản đọc
thẳng từ `schemas/tutor-script/v1/` (bí danh `@schemas`).

Đăng nhập: access token chỉ giữ trong bộ nhớ; refresh token lưu `localStorage` để mở lại trình duyệt không
phải đăng nhập lại. Gặp 401 thì client tự làm mới token một lần rồi gửi lại; hết hạn hẳn thì về trang đăng nhập.
