"""Tài liệu soạn của trình soạn thủ công (authoring/1) và biên dịch sang kịch bản chạy v1.

Thiết kế: docs/thiet-ke/soan-thu-cong.md. Web chỉ gửi tài liệu soạn; Backend dùng module này để kiểm, biên
dịch và chuyển ngược phiên bản cũ.
"""

from excel_core.authoring.schema import FORMAT, authoring_schema_issues, find_authoring_schema_file

__all__ = ["FORMAT", "authoring_schema_issues", "find_authoring_schema_file"]
