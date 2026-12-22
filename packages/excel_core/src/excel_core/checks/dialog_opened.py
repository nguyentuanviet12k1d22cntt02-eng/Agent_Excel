"""dialog_opened — học viên đã mở hộp thoại trong bước hiện tại (ví dụ Insert Function).

File Excel không lưu cách làm ra kết quả: công thức chèn bằng hộp thoại và công thức gõ tay giống hệt nhau.
Chỉ Desktop thấy hộp thoại đang mở; chấm trên file thì không chấm được.
"""

from excel_core.checks.base import CheckContext, CheckResult, CheckSpec, Read

TYPE = "dialog_opened"
CODES = ("dialog_not_opened",)


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    return []


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    if ctx.opened_dialogs is None:
        return CheckResult.not_evaluable("cần quan sát hộp thoại trong phiên Desktop")
    if check["dialog"] in ctx.opened_dialogs:
        return CheckResult.ok()
    return CheckResult.fail(
        "dialog_not_opened", detail=f"Chưa mở hộp thoại {check['dialog']} trong bước này."
    )
