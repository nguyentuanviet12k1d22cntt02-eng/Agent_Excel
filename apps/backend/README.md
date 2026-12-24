# apps/backend — Backend FastAPI

Quản lý người dùng, học liệu, tra cứu giáo trình, vòng đời kịch bản, tiến độ và nhật ký.

- **Package:** `tutor_backend` (trong `src/`). Cấu trúc và trách nhiệm từng thư mục: [cấu trúc thư mục](../../docs/quy-uoc/cau-truc-thu-muc.md#appsbackendsrctutor_backend)
- **Thiết kế:** [kiến trúc](../../docs/thiet-ke/kien-truc.md), [CSDL](../../docs/thiet-ke/csdl.md), [API](../../docs/thiet-ke/openapi.yaml)
- **Được xây dựng ở:** GĐ5 (T5.1 – T5.8) trong [kế hoạch](../../docs/quan-ly/ke-hoach-trien-khai.md)
- **Cài môi trường:** dùng chung `.venv` ở gốc repo, xem [README gốc](../../README.md#bắt-đầu)
- **Cấu hình:** sao chép `.env.example` ở gốc repo thành `apps/backend/.env` rồi điền giá trị. Không commit file `.env`.

## Chạy khi phát triển

```powershell
.venv\Scripts\python -m tutor_backend migrate     # tạo/nâng CSDL (mặc định SQLite apps/backend/storage/dev.db)
.venv\Scripts\python -m tutor_backend serve       # http://127.0.0.1:8000/docs
.venv\Scripts\python -m tutor_backend export-lessons --out <thư mục> [--code <mã bài> ...]
```

`export-lessons` ghi thư viện bài (như `GET /api/v1/library/...` trả về cho Desktop không đăng nhập) ra một thư
mục, cho phòng máy không ra Internet.

## Triển khai: Render + Supabase (T8.2)

| Thành phần | Ở đâu |
|---|---|
| Backend | Render Web Service `https://agent-excel.onrender.com`, gói Free, nhánh `main` (push vào `main` là tự deploy) |
| Web quản trị | Vercel `https://gia-su-excel.vercel.app`, Root Directory `apps/web`, preset Vite, biến `VITE_API_BASE_URL=https://agent-excel.onrender.com/api/v1`; `apps/web/vercel.json` trả `index.html` cho mọi đường dẫn trang (tải lại trang con không bị 404) |
| CSDL | Supabase PostgreSQL, chuỗi **Session pooler** (Render không có IPv6 cho kết nối trực tiếp) |
| File tải lên | Bảng `stored_files` trong cùng CSDL: Render gói Free không có ổ đĩa lâu dài, mỗi lần máy chủ ngủ dậy là thư mục trống. `STORAGE_DIR` chỉ còn là bộ đệm |

Cấu hình trên Render:

| Ô | Giá trị |
|---|---|
| Build Command | `pip install -e ./packages/excel_core -e ./apps/backend` (cài editable để thấy `alembic.ini`, `migrations/`, `schemas/`) |
| Start Command | `python -m tutor_backend migrate && python -m tutor_backend serve --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/health` |
| `PYTHON_VERSION` | `3.14.2` |
| `DATABASE_URL` | Chuỗi Session pooler của Supabase; `postgresql://` được tự đổi thành `postgresql+psycopg://` |
| `JWT_SECRET` | Chuỗi ngẫu nhiên dài, giữ nguyên giữa các lần deploy (đổi là mọi phiên đăng nhập hết hạn và phải nhập lại khóa ở trang Cài đặt AI) |
| `CORS_ORIGINS` | Địa chỉ trang Web quản trị, dạng `["https://gia-su-excel.vercel.app"]` (link xem trước của từng PR trên Vercel không nằm trong danh sách nên không gọi được API) |

Gói Free chỉ có 512 MB bộ nhớ. Hàm mở trọn file `.xlsx` phải mang `@workbook_job` (`services/workbook_job.py`)
để chạy lần lượt và trả bộ nhớ khi xong; chạy vài lượt cùng lúc là Render khởi động lại máy chủ.

Không ghi giá trị thật của `DATABASE_URL`, `JWT_SECRET` vào repo (repo public).

Chuyển dữ liệu từ máy phát triển lên Supabase (chạy trên máy có `dev.db`, đích phải còn trống; `--replace` để
xóa sạch đích rồi chép lại):

```powershell
Copy-Item apps\backend\storage\dev.db $env:TEMP\dev-sao-chep.db
$env:DATABASE_URL = "sqlite:///$($env:TEMP -replace '\\','/')/dev-sao-chep.db"; .venv\Scripts\python -m tutor_backend migrate
$env:DATABASE_URL = "<chuỗi Session pooler của Supabase>"
.venv\Scripts\python -m tutor_backend import-data --source-db "sqlite:///$($env:TEMP -replace '\\','/')/dev-sao-chep.db" --source-files apps\backend\storage\files
```

Render gói Free ngủ sau 15 phút không ai dùng: lần gọi đầu chờ khoảng 1 phút (Desktop chờ tối đa 90 giây khi
tải thư viện bài, 60 giây với các API khác).

CSDL: **PostgreSQL** khi triển khai (`DATABASE_URL=postgresql+psycopg://...`), **SQLite** khi phát triển và test. Model chỉ dùng kiểu có ở cả hai (JSON tự thành JSONB trên PostgreSQL); CI chạy migration và test trên cả SQLite (Windows) và PostgreSQL 16 (Ubuntu).

## Migration

Mỗi thay đổi model đi kèm một migration Alembic trong `migrations/versions/` (tên file ASCII):

```powershell
.venv\Scripts\alembic -c apps\backend\alembic.ini revision --autogenerate -m "them cot x"
```

Rà lại file sinh ra trước khi commit. Test `test_migrations.py` báo đỏ nếu model và migration lệch nhau.

## Lỗi

Mọi lỗi trả về `application/problem+json` dạng `{"code": "...", "message": "...", "errors": [...]}`. `code` ổn định để Web và Desktop hiện thông báo tiếng Việt; service ném `AppError` (`core/errors.py`), router không tự tạo response lỗi.

## Kịch bản hướng dẫn

Backend lưu, kiểm tra, duyệt và phát hành kịch bản v1. Bản đã lưu có thể mở trên Web và chạy thử bằng Desktop. Tính năng tự động sinh kịch bản cũ đã được gỡ trong T5.5.
