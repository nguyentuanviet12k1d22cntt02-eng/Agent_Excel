"""Đọc `latest.json` của bản phát hành mới nhất và quyết định có cần cập nhật không.

Dạng `latest.json` (do `packaging/make_manifest.py` sinh khi phát hành):

    {
      "version": "0.2.0",
      "minimum_version": "0.1.0",
      "installer_url": "https://github.com/<chủ>/<repo>/releases/download/v0.2.0/GiaSuExcel-Setup-0.2.0.exe",
      "sha256": "<64 ký tự hex>",
      "notes": "Những thay đổi chính…"
    }

`minimum_version`: bản thấp hơn số này không còn dùng được với Backend hoặc lược đồ kịch bản hiện tại, phải
cập nhật mới chạy tiếp.
"""

import logging
import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Đường dẫn `releases/latest/download/...` của GitHub luôn trỏ tới bản phát hành mới nhất (bỏ qua bản nháp và
# bản thử nghiệm), không đi qua GitHub API nên không bị giới hạn số lần gọi.
DEFAULT_MANIFEST_URL = (
    "https://github.com/nguyentuanviet12k1d22cntt02-eng/Agent_Excel/releases/latest/download/latest.json"
)
# Đặt biến này thì dùng địa chỉ khác (máy chủ thử, phòng máy có bản sao nội bộ) và bật kiểm tra cả khi chạy
# từ mã nguồn.
MANIFEST_URL_ENV = "TUTOR_UPDATE_MANIFEST_URL"
# Mất mạng thì không để học viên chờ lâu lúc mở app.
CHECK_TIMEOUT_SECONDS = 5

_VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

type Version = tuple[int, int, int]


class UpdateError(RuntimeError):
    """Không kiểm tra hoặc không tải được bản cập nhật; thông báo tiếng Việt để hiện cho người dùng."""


@dataclass(frozen=True)
class UpdateInfo:
    """Mô tả một bản phát hành Desktop, đọc từ `latest.json`."""

    version: str
    minimum_version: str
    installer_url: str
    sha256: str
    notes: str = ""

    def is_newer_than(self, current: str) -> bool:
        return parse_version(self.version) > parse_version(current)

    def is_required_for(self, current: str) -> bool:
        """Bản đang chạy thấp hơn bản tối thiểu thì phải cập nhật."""
        return parse_version(current) < parse_version(self.minimum_version)


def parse_version(text: str) -> Version:
    """`"0.2.0"` hoặc `"v0.2.0"` thành `(0, 2, 0)` để so sánh đúng thứ tự (0.10.0 > 0.9.0)."""
    match = _VERSION_RE.match(text.strip())
    if match is None:
        raise UpdateError(f"Số phiên bản không hợp lệ: {text!r}")
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch


def parse_manifest(data: Any) -> UpdateInfo:
    """Kiểm từng trường của `latest.json`; file sai dạng thì báo lỗi thay vì tải nhầm."""
    if not isinstance(data, Mapping):
        raise UpdateError("Thông tin bản cập nhật không đúng dạng")
    fields = {name: data.get(name) for name in ("version", "minimum_version", "installer_url", "sha256")}
    missing = [name for name, value in fields.items() if not isinstance(value, str) or not value]
    if missing:
        raise UpdateError(f"Thông tin bản cập nhật thiếu trường: {', '.join(missing)}")
    info = UpdateInfo(
        version=fields["version"],
        minimum_version=fields["minimum_version"],
        installer_url=fields["installer_url"],
        sha256=fields["sha256"].lower(),
        notes=str(data.get("notes") or ""),
    )
    parse_version(info.version)
    parse_version(info.minimum_version)
    # Chỉ tải qua HTTPS để không bị tráo file trên đường truyền.
    if not info.installer_url.startswith("https://"):
        raise UpdateError("Địa chỉ tải bản cập nhật phải dùng HTTPS")
    if not _SHA256_RE.match(info.sha256):
        raise UpdateError("Mã SHA-256 của bản cập nhật không hợp lệ")
    return info


def fetch_update_info(
    url: str, *, transport: httpx.BaseTransport | None = None, timeout: float = CHECK_TIMEOUT_SECONDS
) -> UpdateInfo:
    """Tải và đọc `latest.json`."""
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True, transport=transport) as client:
            response = client.get(url)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        raise UpdateError(f"Máy chủ cập nhật báo lỗi {exc.response.status_code}") from exc
    except httpx.HTTPError as exc:
        raise UpdateError("Không kết nối được máy chủ cập nhật") from exc
    except ValueError as exc:
        raise UpdateError("Thông tin bản cập nhật không phải JSON") from exc
    return parse_manifest(data)


def manifest_url(environ: Mapping[str, str] = os.environ) -> str:
    return environ.get(MANIFEST_URL_ENV) or DEFAULT_MANIFEST_URL


def update_check_enabled(environ: Mapping[str, str] = os.environ) -> bool:
    """Chỉ bản đã đóng gói mới tự cập nhật; chạy từ mã nguồn thì cập nhật bằng git (trừ khi đặt biến môi
    trường để thử)."""
    return bool(getattr(sys, "frozen", False)) or bool(environ.get(MANIFEST_URL_ENV))
