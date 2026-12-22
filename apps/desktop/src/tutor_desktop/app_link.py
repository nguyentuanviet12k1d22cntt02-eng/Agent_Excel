"""Link mở app từ trang quản trị: `giasuexcel://record/<id bài>`, `giasuexcel://preview/<id bản kịch bản>`.

Bộ cài đăng ký giao thức `giasuexcel` cho người dùng hiện tại (installer.iss), nên trên Web giảng viên bấm nút
là trình duyệt mở app đã cài, không phải chạy lệnh. Link chỉ mang loại việc và một id dạng UUID: không mang
địa chỉ máy chủ hay khóa đăng nhập: link lạ không đưa được app tới máy chủ khác hay đăng nhập thay ai.
"""

import uuid
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

SCHEME = "giasuexcel"
ACTIONS = ("record", "preview")


class AppLinkError(ValueError):
    pass


@dataclass(frozen=True)
class AppLink:
    action: str  # record: ghi thao tác cho bài tập; preview: chạy thử bản kịch bản
    target_id: str


def parse_app_link(text: str) -> AppLink:
    parts = urlsplit(text.strip())
    if parts.scheme.lower() != SCHEME:
        raise AppLinkError(f"Link không phải của Gia sư Excel: {text[:80]}")
    # Trình duyệt có thể gửi giasuexcel://record/<id> hoặc giasuexcel:record/<id>, có hoặc không có "/" cuối
    path = [unquote(piece) for piece in f"{parts.netloc}/{parts.path}".split("/") if piece]
    if len(path) != 2 or path[0].lower() not in ACTIONS:
        raise AppLinkError(f"Link không đúng dạng giasuexcel://record/<id>: {text[:80]}")
    try:
        target = uuid.UUID(path[1])
    except ValueError:
        raise AppLinkError(f"Id trong link không hợp lệ: {path[1][:40]}") from None
    return AppLink(path[0].lower(), str(target))
