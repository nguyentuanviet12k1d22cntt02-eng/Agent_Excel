"""Backend cho kiểm thử đầu cuối Playwright (bước 1.8): CSDL SQLite mới mỗi lần chạy, một tài khoản thử.

Chạy bởi playwright.config.ts (webServer). Đọc từ biến môi trường: E2E_DIR (thư mục tạm, bị xóa và tạo lại),
E2E_EMAIL, E2E_PASSWORD (tài khoản quản trị thử, sinh ngẫu nhiên mỗi lần chạy), E2E_BACKEND_PORT.
"""

import io
import os
import shutil
import sys
from pathlib import Path

from tutor_backend.__main__ import main


def run() -> int:
    folder = Path(os.environ["E2E_DIR"])
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "storage").mkdir(parents=True)
    os.environ["DATABASE_URL"] = f"sqlite:///{(folder / 'e2e.db').as_posix()}"
    os.environ["STORAGE_DIR"] = str(folder / "storage")
    os.environ.setdefault("JWT_SECRET", os.urandom(32).hex())
    if code := main(["migrate"]):
        return code
    sys.stdin = io.StringIO(os.environ["E2E_PASSWORD"] + "\n")
    command = ["create-admin", "--email", os.environ["E2E_EMAIL"], "--full-name", "Giảng viên E2E"]
    if code := main([*command, "--password-stdin"]):
        return code
    return main(["serve", "--host", "127.0.0.1", "--port", os.environ.get("E2E_BACKEND_PORT", "8031")])


if __name__ == "__main__":
    raise SystemExit(run())
