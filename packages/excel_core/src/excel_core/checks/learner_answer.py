"""Chấm câu trả lời bằng chữ do học viên gửi trong phiên Desktop."""

from unicodedata import normalize

from excel_core.checks.base import CheckContext, CheckResult, CheckSpec, Read

TYPE = "learner_answer"
CODES = ("answer_required", "wrong_answer")


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    """Câu trả lời do học viên nhập, không cần đọc ô Excel."""
    return []


def matches(check: CheckSpec, answer: str) -> bool:
    """So câu trả lời sau khi chuẩn hóa Unicode, hoa thường và khoảng trắng hai đầu."""
    return normalize("NFC", answer.strip()).casefold() == normalize("NFC", check["answer"].strip()).casefold()


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    """Chấm câu trả lời đã gửi trong phiên học."""
    answer = ctx.learner_answer
    if answer is None:
        return CheckResult.not_evaluable("học viên nhập câu trả lời trên Desktop")
    if not answer.strip():
        return CheckResult.fail("answer_required")
    return CheckResult.ok() if matches(check, answer) else CheckResult.fail("wrong_answer")
