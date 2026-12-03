"""Tài liệu soạn của trình soạn thủ công (authoring/1) và biên dịch sang kịch bản chạy v1.

Thiết kế: docs/thiet-ke/soan-thu-cong.md. Web chỉ gửi tài liệu soạn; Backend dùng module này để kiểm, biên
dịch và chuyển ngược phiên bản cũ.
"""

from excel_core.authoring.compile import CompileResult, compile_authoring
from excel_core.authoring.decompile import decompile_script
from excel_core.authoring.issues import AuthoringIssue, Code, Level
from excel_core.authoring.schema import FORMAT, authoring_schema_issues, find_authoring_schema_file
from excel_core.authoring.self_check import CheckState, DraftSelfCheck, check_state, draft_self_check
from excel_core.authoring.try_out import DraftTryOut, draft_try_out

__all__ = [
    "FORMAT",
    "AuthoringIssue",
    "CheckState",
    "Code",
    "CompileResult",
    "DraftSelfCheck",
    "DraftTryOut",
    "Level",
    "authoring_schema_issues",
    "check_state",
    "compile_authoring",
    "decompile_script",
    "draft_self_check",
    "draft_try_out",
    "find_authoring_schema_file",
]
