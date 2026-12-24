"""Tài liệu soạn của trình soạn thủ công (authoring/1) và biên dịch sang kịch bản chạy v1.

Thiết kế: docs/thiet-ke/soan-thu-cong.md. Web chỉ gửi tài liệu soạn; Backend dùng module này để kiểm, biên
dịch và chuyển ngược phiên bản cũ.
"""

from excel_core.authoring.compile import CompileResult, compile_authoring
from excel_core.authoring.decompile import decompile_script
from excel_core.authoring.issues import AuthoringIssue, Code, Level
from excel_core.authoring.schema import FORMAT, authoring_schema_issues, find_authoring_schema_file
from excel_core.authoring.self_check import (
    CheckState,
    DraftSelfCheck,
    check_state,
    draft_self_check,
    draft_self_check_snapshots,
)
from excel_core.authoring.try_out import DraftTryOut, draft_try_out
from excel_core.authoring.wrong_answers import StepProbe, WrongAnswer, draft_probe, probe_steps

__all__ = [
    "FORMAT",
    "AuthoringIssue",
    "CheckState",
    "Code",
    "CompileResult",
    "DraftSelfCheck",
    "DraftTryOut",
    "Level",
    "StepProbe",
    "WrongAnswer",
    "authoring_schema_issues",
    "check_state",
    "compile_authoring",
    "decompile_script",
    "draft_probe",
    "draft_self_check",
    "draft_self_check_snapshots",
    "draft_try_out",
    "find_authoring_schema_file",
    "probe_steps",
]
