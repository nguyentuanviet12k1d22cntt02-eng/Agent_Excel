"""answered — ô trả lời tự do đã được điền: có nội dung và khác nội dung sẵn trên file đề ("?", "Trả lời:").

Câu tự luận có nhiều cách viết đúng nên không so với đáp án (`value_equals` so nguyên văn từng chữ);
nội dung câu trả lời do giảng viên đọc.
"""

from excel_core.checks.base import (
    CheckContext,
    CheckResult,
    CheckSpec,
    Failures,
    Read,
    cell_read,
    check_range,
)
from excel_core.checks.values import values_equal
from excel_core.snapshot import PropertyGroup

TYPE = "answered"
CODES = ("not_answered",)


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    rng = check["range"]
    return [
        cell_read("current", sheet, rng, PropertyGroup.VALUES),
        cell_read("starter", sheet, rng, PropertyGroup.VALUES),
    ]


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    target = check_range(check)
    current, starter = ctx.sheet(check), ctx.sheet(check, "starter")
    current.require(target, PropertyGroup.VALUES)
    starter.require(target, PropertyGroup.VALUES)
    failures = Failures(CODES)
    for address in target.cells():
        now, before = current.cell(address).value, starter.cell(address).value
        if isinstance(now, str):
            now = now.strip() or None
        if isinstance(before, str):
            before = before.strip() or None
        if now is None or values_equal(now, before):
            failures.add("not_answered", address)
    return failures.result()
