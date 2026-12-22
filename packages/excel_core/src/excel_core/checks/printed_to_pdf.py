"""printed_to_pdf — học viên đã in ra PDF, đúng khoảng trang và số bản nếu đề yêu cầu.

Không thấy trong workbook: Desktop bắt sự kiện WorkbookBeforePrint (T2.4) và đọc ô Copies, Pages, to trên
trang in ngay trước đó. Không đọc được các ô này (in bằng lệnh khác, giao diện Excel lạ) thì chỉ xét đã in hay
chưa, để học viên không bị kẹt.

Khi chấm trên file (Backend tự kiểm), điều kiện này không chấm được.
"""

from excel_core.checks.base import CheckContext, CheckResult, CheckSpec, Read

TYPE = "printed_to_pdf"
CODES = ("not_printed", "wrong_print_pages", "wrong_copies")


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    return []


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    if ctx.printed_to_pdf is None:
        return CheckResult.not_evaluable("chỉ Desktop chấm được (sự kiện in)")
    if not ctx.printed_to_pdf:
        return CheckResult.fail("not_printed")
    job = ctx.print_job
    if job is None:
        return CheckResult.ok()
    for key, actual in (("from_page", job.from_page), ("to_page", job.to_page)):
        if key in check and check[key] != actual:
            return CheckResult.fail("wrong_print_pages", detail=f"Cần {key}={check[key]}, đã in {actual}.")
    if "copies" in check and check["copies"] != job.copies:
        return CheckResult.fail("wrong_copies", detail=f"Cần {check['copies']} bản, đã in {job.copies}.")
    return CheckResult.ok()
