"""Tự kiểm tra và cài bản Desktop mới (T7.10).

Mỗi bản phát hành trên GitHub Releases có file cài đặt Inno Setup và `latest.json` mô tả bản đó. Desktop đọc
`latest.json` của bản mới nhất khi khởi động, so phiên bản, tải file cài đặt, kiểm SHA-256 rồi giao cho trình
cài đặt chạy (app tự thoát để trình cài đặt ghi đè được file).
"""

from tutor_desktop.update.installer import DownloadThread, download_installer, launch_installer
from tutor_desktop.update.manifest import (
    UpdateError,
    UpdateInfo,
    fetch_update_info,
    manifest_url,
    parse_version,
    update_check_enabled,
)

__all__ = [
    "DownloadThread",
    "UpdateError",
    "UpdateInfo",
    "download_installer",
    "fetch_update_info",
    "launch_installer",
    "manifest_url",
    "parse_version",
    "update_check_enabled",
]
