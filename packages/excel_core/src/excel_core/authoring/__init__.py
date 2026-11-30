"""Tài liệu soạn của trình soạn thủ công (authoring/1) và biên dịch sang kịch bản chạy v1.

Thiết kế: docs/thiet-ke/soan-thu-cong.md. Web chỉ gửi tài liệu soạn; Backend dùng module này để kiểm, biên
dịch và chuyển ngược phiên bản cũ.
"""

from excel_core.authoring.compile import CompileResult, compile_authoring
from excel_core.authoring.decompile import decompile_script
from excel_core.authoring.issues import AuthoringIssue, Code, Level
from excel_core.authoring.schema import FORMAT, authoring_schema_issues, find_authoring_schema_file

__all__ = [
    "FORMAT",
    "AuthoringIssue",
    "Code",
    "CompileResult",
    "Level",
    "authoring_schema_issues",
    "compile_authoring",
    "decompile_script",
    "find_authoring_schema_file",
]
