"""Học viên đã làm đúng chuỗi thao tác được dẫn của bước (T6.13): bước soạn bằng cách làm mẫu trên Excel đạt
khi người làm chọn đúng vùng, bấm đúng công cụ theo đúng thứ tự đã ghi, chuỗi không bị gãy giữa chừng.

`through` là số thao tác đầu của `guide` phải xong (bộ biên dịch điền theo vị trí khối: Red Flag là số thao
tác đứng trước nó, Kiểm chứng ở cuối bước là cả chuỗi). Chỉ Desktop theo dõi được chuỗi thao tác (sự kiện
chọn vùng, lần bấm trên Ribbon và hộp thoại); chấm trên file thì không chấm được.
"""

from excel_core.checks.base import CheckContext, CheckResult, CheckSpec, Read

TYPE = "actions_done"
CODES = ("actions_incomplete",)


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    """Chuỗi thao tác là tín hiệu trực tiếp trong phiên, không đọc từ file Excel."""
    return []


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    if ctx.guide_progress is None:
        return CheckResult.not_evaluable("cần theo dõi chuỗi thao tác trong phiên Desktop")
    if ctx.guide_progress >= int(check.get("through", 0)):
        return CheckResult.ok()
    return CheckResult.fail(
        "actions_incomplete",
        detail=f"Mới làm đúng {ctx.guide_progress}/{check.get('through')} thao tác đầu của chuỗi.",
    )
