"""defined_name — tên vùng (Name Manager): đã đặt và trỏ đúng vùng, hoặc đã xóa.

`sheet` và `range` của điều kiện là vùng mà tên phải trỏ tới; không có `range` thì chỉ kiểm có tên. Excel
không phân biệt hoa thường trong tên vùng nên ở đây cũng vậy.
"""

from excel_core.address import parse_range
from excel_core.checks.base import CheckContext, CheckResult, CheckSpec, CheckSpecError, Read, sheet_read
from excel_core.names import name_target
from excel_core.snapshot import PropertyGroup, SnapshotMissingError, same_sheet

TYPE = "defined_name"
CODES = ("missing_name", "wrong_name_scope", "wrong_name_range", "name_still_exists")


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    return [sheet_read("current", sheet, PropertyGroup.NAMES)]


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    names = ctx.current.names
    if names is None:
        raise SnapshotMissingError("chưa đọc danh sách tên vùng")
    wanted = str(check["name"]).casefold()
    if check.get("exists") is False:
        # Tên chỉ dùng trong một trang tính ghi "Trang!tên": còn ở đâu cũng là chưa xóa
        left = [name for name in names if name.rsplit("!", 1)[-1].casefold() == wanted]
        return (
            CheckResult.fail("name_still_exists", detail=f"còn tên {left[0]}") if left else CheckResult.ok()
        )
    refers_to = next((ref for name, ref in names.items() if name.casefold() == wanted), None)
    if refers_to is None:
        local = next((n for n in names if n.rsplit("!", 1)[-1].casefold() == wanted), None)
        if local:
            return CheckResult.fail("wrong_name_scope", detail=f"tên chỉ dùng được trong một trang: {local}")
        return CheckResult.fail("missing_name", detail=f"chưa có tên {check['name']}")
    if "range" not in check:
        return CheckResult.ok()
    try:
        area = parse_range(check["range"])
    except ValueError as exc:
        raise CheckSpecError(str(exc)) from exc
    target = name_target(refers_to)
    sheet = check.get("sheet") or ctx.default_sheet
    if target is None or not same_sheet(target[0], sheet) or target[1] != area:
        return CheckResult.fail("wrong_name_range", detail=f"đang trỏ tới {refers_to}")
    return CheckResult.ok()
