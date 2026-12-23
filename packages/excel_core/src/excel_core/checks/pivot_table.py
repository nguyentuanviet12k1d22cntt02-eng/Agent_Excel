"""pivot_table — PivotTable: nguồn dữ liệu, trường ở từng khu vực, cách trình bày, dòng tổng, kiểu.

`range` là ô đặt PivotTable (hoặc vùng chạm vào nó): bảng to nhỏ theo dữ liệu nên không so cả vùng. Chỉ kiểm
những gì có ghi. Tên trường là tên cột của dữ liệu nguồn, không phân biệt hoa thường; thứ tự trường có tính.
"""

from collections.abc import Callable, Sequence

from excel_core.address import parse_range
from excel_core.checks.base import CheckContext, CheckResult, CheckSpec, CheckSpecError, Read, sheet_read
from excel_core.pivot import date_family, field_key
from excel_core.snapshot import PivotInfo, PropertyGroup

TYPE = "pivot_table"
CODES = (
    "missing_pivot",
    "wrong_pivot_place",
    "wrong_pivot_source",
    "wrong_pivot_rows",
    "wrong_pivot_columns",
    "wrong_pivot_filters",
    "wrong_pivot_values",
    "wrong_pivot_function",
    "wrong_pivot_label",
    "wrong_pivot_layout",
    "wrong_pivot_subtotals",
    "wrong_pivot_totals",
    "wrong_pivot_style",
    "wrong_pivot_name",
    "pivot_still_exists",
)
LAYOUTS = {"compact": "Compact Form", "outline": "Outline Form", "tabular": "Tabular Form"}
SUBTOTALS = {"none": "không hiện", "top": "ở đầu nhóm", "bottom": "ở cuối nhóm"}


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    return [sheet_read("current", sheet, PropertyGroup.PIVOTS)]


def _same(left: str | None, right: str | None) -> bool:
    return field_key(left or "") == field_key(right or "")


def _shown(actual: Sequence[str], wanted: Sequence[str]) -> list[str]:
    """Kéo trường ngày vào thì Excel thêm cả "Months (Ngày bán)", "Days (Ngày bán)" và "Ngày bán", bảng chỉ mở
    tới cấp đầu tiên: các cấp sau của cùng trường ngày không tính, trừ khi bài yêu cầu."""
    keys = {field_key(name) for name in wanted}
    seen: set[str] = set()
    kept = []
    for name in actual:
        family = date_family(name) or field_key(name)
        if family in seen and field_key(name) not in keys:
            continue
        if date_family(name):
            seen.add(family)
        kept.append(name)
    return kept


def _fields_differ(actual: Sequence[str], wanted: Sequence[str]) -> bool:
    return [field_key(n) for n in _shown(actual, wanted)] != [field_key(n) for n in wanted]


def _names(fields: Sequence[str]) -> str:
    return "đang có " + ", ".join(fields) if fields else "đang trống"


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    sheet = ctx.sheet(check)
    sheet.require_sheet_group(PropertyGroup.PIVOTS)
    try:
        area = parse_range(check["range"]) if "range" in check else None
        source = parse_range(check["source"]) if "source" in check else None
    except ValueError as exc:
        raise CheckSpecError(str(exc)) from exc
    near = [p for p in sheet.pivots if area is None or parse_range(p.range).intersects(area)]
    if check.get("exists") is False:
        return CheckResult.fail("pivot_still_exists", detail=_place(near[0])) if near else CheckResult.ok()
    if not sheet.pivots:
        return CheckResult.fail("missing_pivot")
    if not near:
        return CheckResult.fail("wrong_pivot_place", detail=_place(sheet.pivots[0]))
    wanted_source = f"{check.get('source_sheet') or sheet.name}!{source}" if source else None
    # Trang có nhiều PivotTable: báo lỗi theo bảng đúng nhiều nhất
    results = [_grade(check, pivot, wanted_source) for pivot in near]
    return max(results, key=lambda item: item[0])[1]


def _place(pivot: PivotInfo) -> str:
    return f"PivotTable đang ở {pivot.range}"


def _grade(check: CheckSpec, pivot: PivotInfo, source: str | None) -> tuple[int, CheckResult]:
    """(Số mục đúng trước khi gặp mục sai, kết quả)."""
    rules: list[Callable[[], CheckResult | None]] = [
        lambda: _source(pivot, source),
        lambda: _axis(check, "row_fields", pivot.rows, "wrong_pivot_rows"),
        lambda: _axis(check, "column_fields", pivot.columns, "wrong_pivot_columns"),
        lambda: _axis(check, "filter_fields", pivot.filters, "wrong_pivot_filters"),
        lambda: _values(check, pivot),
        lambda: _design(check, pivot),
    ]
    for passed, rule in enumerate(rules):
        if (failure := rule()) is not None:
            return passed, failure
    return len(rules), CheckResult.ok()


def _source(pivot: PivotInfo, wanted: str | None) -> CheckResult | None:
    # Data Model không ghi vùng nguồn: không kiểm được, không bắt lỗi
    if wanted is None or pivot.source is None or pivot.source.casefold() == wanted.casefold():
        return None
    return CheckResult.fail("wrong_pivot_source", detail=f"đang lấy từ {pivot.source}")


def _axis(check: CheckSpec, key: str, actual: Sequence[str], code: str) -> CheckResult | None:
    if key not in check or not _fields_differ(actual, check[key]):
        return None
    return CheckResult.fail(code, detail=_names(actual))


def _values(check: CheckSpec, pivot: PivotInfo) -> CheckResult | None:
    if "values" not in check:
        return None
    wanted = check["values"]
    if [field_key(v.field) for v in pivot.values] != [field_key(v["field"]) for v in wanted]:
        return CheckResult.fail("wrong_pivot_values", detail=_names([v.field for v in pivot.values]))
    for value, item in zip(pivot.values, wanted, strict=True):
        if "function" in item and value.function and value.function != item["function"]:
            how = value.function.replace("_", " ").title()
            return CheckResult.fail("wrong_pivot_function", detail=f"{value.field} đang tính bằng {how}")
    for value, item in zip(pivot.values, wanted, strict=True):
        if "label" in item and not _same(value.label, item["label"]):
            return CheckResult.fail("wrong_pivot_label", detail=f"đang ghi “{value.label}”")
    return None


def _design(check: CheckSpec, pivot: PivotInfo) -> CheckResult | None:
    if "layout" in check and pivot.layout != check["layout"]:
        detail = f"đang là {LAYOUTS[pivot.layout]}" if pivot.layout else "chưa có trường ở hàng"
        return CheckResult.fail("wrong_pivot_layout", detail=detail)
    if "subtotals" in check and pivot.subtotals != check["subtotals"]:
        detail = f"đang {SUBTOTALS[pivot.subtotals]}" if pivot.subtotals else "chưa đủ hai trường ở hàng"
        return CheckResult.fail("wrong_pivot_subtotals", detail=detail)
    for key, actual, label in (
        ("total_row", pivot.total_row, "dòng Grand Total ở cuối bảng"),
        ("total_col", pivot.total_col, "cột Grand Total ở bên phải"),
    ):
        if key in check and actual != check[key]:
            return CheckResult.fail(
                "wrong_pivot_totals", detail=f"{'đang có' if actual else 'chưa có'} {label}"
            )
    if "style" in check and (pivot.style or "").casefold() != check["style"].casefold():
        return CheckResult.fail("wrong_pivot_style", detail=f"đang là {pivot.style or 'không kiểu'}")
    if "banded_rows" in check and pivot.banded_rows != check["banded_rows"]:
        detail = "đang bật Banded Rows" if pivot.banded_rows else "chưa bật Banded Rows"
        return CheckResult.fail("wrong_pivot_style", detail=detail)
    if "name" in check and not _same(pivot.name, check["name"]):
        return CheckResult.fail("wrong_pivot_name", detail=f"đang tên là {pivot.name}")
    return None
