"""Địa chỉ Backend mà app dùng: máy chủ trên Render (T8.2), đổi được bằng biến môi trường.

Học viên không phải nhập địa chỉ máy chủ: thư viện bài và màn hình đăng nhập đều dùng địa chỉ này. Phòng máy
có Backend riêng, hay khi phát triển, đặt `TUTOR_SERVER_URL` (ví dụ `http://127.0.0.1:8000`).
"""

import os
from collections.abc import Mapping

DEFAULT_SERVER_URL = "https://agent-excel.onrender.com"
SERVER_URL_ENV = "TUTOR_SERVER_URL"
# Mặc định của các bản trước 0.4.0: gặp trong cài đặt đã lưu thì coi như chưa chọn máy chủ
LEGACY_DEFAULT_SERVER = "http://127.0.0.1:8000"


def server_url(environ: Mapping[str, str] = os.environ) -> str:
    return (environ.get(SERVER_URL_ENV) or DEFAULT_SERVER_URL).rstrip("/")
