"""Suy ra điều kiện soạn bài từ khác biệt giữa hai workbook, rồi kiểm lại bằng bộ chấm."""

import re
from collections.abc import Iterable
from dataclasses import asdict, replace
from typing import Any

from excel_core.address import parse_range
from excel_core.checks import CheckContext, CheckStatus, run_check
from excel_core.diff import Change, ChangeKind, pivot_pairs
from excel_core.formula import FormulaError, all_calls, function_calls
from excel_core.names import name_target, restore_names
from excel_core.script.schema import valid_step_check
from excel_core.snapshot import (
    NumberFormatInfo,
    PivotInfo,
    PivotValue,
    SheetSnapshot,
    SnapshotMissingError,
    WorkbookSnapshot,
    display_text,
)

type Check = dict[str, Any]

# Chữ đề đặt sẵn ở ô chờ trả lời: "?", "…", "Trả lời:"
_ANSWER_SLOT = re.compile(r"\s*(\?+|…+|\.{3,}|(câu )?trả lời\s*:?\s*[?….]*)\s*", re.IGNORECASE)
MIN_ANSWER_WORDS = 4
# Tên và kiểu Excel tự đặt khi nhấn Ctrl+T: không phải yêu cầu của bài
AUTO_TABLE_NAME = re.compile(r"(Table|Bảng)_?\s*\d+", re.IGNORECASE)
DEFAULT_TABLE_STYLE = "TableStyleMedium2"
AUTO_PIVOT_NAME = re.compile(r"PivotTable\s*\d+", re.IGNORECASE)
DEFAULT_PIVOT_STYLE = "PivotStyleLight16"
# Hàm chỉ tính các dòng đang hiện: kết quả đổi theo bộ lọc
VISIBLE_ONLY_FUNCTIONS = frozenset({"SUBTOTAL", "AGGREGATE"})


def _is_free_answer(sheet: str, address: str, starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> bool:
    """Ô "?", "Trả lời:" của đề được đáp án điền cả câu: câu tự luận, không thể so từng chữ."""
    if sheet not in starter.sheets:
        return False
    for cell in parse_range(address).cells():
        before, after = starter.sheets[sheet].cell(cell).value, solution.sheets[sheet].cell(cell).value
        if not isinstance(before, str) or not _ANSWER_SLOT.fullmatch(before):
            return False
        if not isinstance(after, str) or len(after.split()) < MIN_ANSWER_WORDS:
            return False
    return True


def _depends_on_filter(
    sheet: str, address: str, starter: WorkbookSnapshot, solution: WorkbookSnapshot
) -> bool:
    """Ô dùng SUBTOTAL/AGGREGATE mà đáp án ẩn, lọc dòng khác đề: giá trị trong đáp án là giá trị sau khi lọc,
    học viên nhập đúng công thức nhưng chưa lọc (hoặc bỏ lọc) có giá trị khác, không so giá trị được."""
    after, before = solution.sheets[sheet], starter.sheets.get(sheet)
    if after.hidden_rows == (before.hidden_rows if before is not None else frozenset()):
        return False
    for _, cell in after.iter_cells(parse_range(address)):
        try:
            if cell.formula and any(c.name in VISIBLE_ONLY_FUNCTIONS for c in all_calls(cell.formula)):
                return True
        except FormulaError:
            continue
    return False


def _table_checks(change: Change, sheet: SheetSnapshot) -> list[Check]:
    """Hai điều kiện: đã là Table đúng vùng; tên, dòng tổng, kiểu bảng nếu khác mặc định của Excel."""
    base = {"type": "excel_table", "range": change.range}
    if not change.after:
        return [{**base, "exists": False}]
    table = next(t for t in sheet.tables if t.range == change.range)
    area = parse_range(table.range)
    if table.totals_row:
        base["range"] = str(replace(area, max_row=area.max_row - 1))
    fields: Check = {}
    if not AUTO_TABLE_NAME.fullmatch(table.name):
        fields["name"] = table.name
    if table.totals_row or "có dòng tổng" in change.before:
        fields["totals_row"] = table.totals_row
    if table.style and table.style != DEFAULT_TABLE_STYLE:
        fields["style"] = table.style
    made = [] if change.before else [base]
    return [*made, *([{**base, **fields}] if fields else [])]


def _pivot_values(pivot: PivotInfo, *, labels: bool = False) -> list[Check]:
    return [
        {
            "field": value.field,
            **({"function": value.function} if value.function and not labels else {}),
            **({"label": value.label} if labels and _named_by_hand(value) else {}),
        }
        for value in pivot.values
    ]


def _named_by_hand(value: PivotValue) -> bool:
    """Tên hiển thị khác tên Excel tự đặt ("Sum of Doanh thu", "Count of Doanh thu")."""
    return not re.fullmatch(rf"\w+( \w+)? of {re.escape(value.field)}\d*", value.label, re.IGNORECASE)


def _pivot_checks(change: Change, before: SheetSnapshot, after: SheetSnapshot) -> list[Check]:
    """Mỗi điều kiện là một việc của học viên: tạo bảng, đưa trường vào, rồi từng chỗ trình bày khác mặc định
    của Excel (bảng mới) hoặc khác đề (bảng có sẵn)."""
    base: Check = {"type": "pivot_table", "range": str(parse_range(change.range or "")).partition(":")[0]}
    if not change.after:
        return [{**base, "exists": False}]
    old, new = next(pair for pair in pivot_pairs(before, after)[0] if pair[1].range == change.range)
    checks: list[Check] = []
    if old is None:
        source_sheet, _, source = (new.source or "").rpartition("!")
        if source_sheet and re.fullmatch(r"[A-Z]+\d+:[A-Z]+\d+", source):
            other = {} if source_sheet == after.name else {"source_sheet": source_sheet}
            checks.append({**base, "source": source, **other})
        old = PivotInfo("", new.range, style=DEFAULT_PIVOT_STYLE)
    axes = {
        "row_fields": (old.rows, new.rows),
        "column_fields": (old.columns, new.columns),
        "filter_fields": (old.filters, new.filters),
    }
    fields: Check = {key: list(now) for key, (was, now) in axes.items() if was != now}
    if _pivot_values(old) != _pivot_values(new):
        fields["values"] = _pivot_values(new)
    if fields:
        checks.append({**base, **fields})
    labels = _pivot_values(new, labels=True)
    if any("label" in value for value in labels) and labels != _pivot_values(old, labels=True):
        checks.append({**base, "values": labels})
    layout = old.layout or "compact"
    if new.layout and new.layout != layout:
        checks.append({**base, "layout": new.layout})
    subtotals = old.subtotals or "top"
    if new.layout == "tabular" and subtotals == "top":
        subtotals = "bottom"  # Tabular Form không có dòng tổng ở đầu nhóm, Excel tự chuyển xuống cuối
    if new.subtotals and new.subtotals != subtotals:
        checks.append({**base, "subtotals": new.subtotals})
    totals = {
        **({"total_row": new.total_row} if new.rows and new.total_row != old.total_row else {}),
        **({"total_col": new.total_col} if new.columns and new.total_col != old.total_col else {}),
    }
    if totals:
        checks.append({**base, **totals})
    if new.style and new.style != old.style:
        checks.append({**base, "style": new.style})
    if new.banded_rows != old.banded_rows:
        checks.append({**base, "banded_rows": new.banded_rows})
    if new.name != old.name and not AUTO_PIVOT_NAME.fullmatch(new.name):
        checks.append({**base, "name": new.name})
    return checks


def _candidates(change: Change, starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> list[Check]:
    kind, address = change.kind, change.range
    if kind == ChangeKind.SHEET_ADDED:
        return [{"type": "sheet_exists", "name_pattern": re.escape(change.sheet.strip())}]
    sheet = solution.sheets.get(change.sheet)
    if sheet is None:
        return []
    if kind == ChangeKind.AUTOFILTER and sheet.autofilter:
        data = sheet.autofilter
        base = {"type": "autofilter", "range": data.range}
        return [
            # Không đọc được tiêu chí (lọc theo nhóm ngày): chỉ kiểm đúng cột, dòng bị ẩn kiểm phần còn lại
            {**base, "column": name, **({"criteria": list(values)} if values else {})}
            for name, values in data.columns.items()
        ] or [base]
    if kind == ChangeKind.PAGE_SETUP and sheet.page_setup:
        data = sheet.page_setup
        # Đầu/cuối trang (ví dụ số trang "&P" ở giữa chân trang): mỗi vị trí có chữ một điều kiện
        texts = [
            {"type": "header_footer", "position": position, "contains": text[:100]}
            for position, text in data.header_footer.items()
            if text.strip()
        ]
        # Chữ đề có sẵn mà đáp án bỏ (THVP02 Bài 13: số trang cũ bên phải chân trang)
        old = starter.sheets.get(change.sheet)
        before = old.page_setup if old is not None else None
        texts += [
            {"type": "header_footer_empty", "position": position}
            for position, text in (before.header_footer.items() if before is not None else ())
            if text.strip() and not data.header_footer.get(position, "").strip()
        ]
        fields: Check = {
            "orientation": data.orientation,
            "center_horizontally": data.center_horizontally,
            "margins_cm": dict(zip(("top", "bottom", "left", "right"), data.margins_cm, strict=True)),
            **({"paper_size": data.paper_size} if data.paper_size else {}),
            **({"print_area": data.print_area} if data.print_area else {}),
            **({"print_area_cleared": True} if before and before.print_area and not data.print_area else {}),
            **({"title_rows": data.title_rows} if data.title_rows else {}),
            **({"title_cols": data.title_cols} if data.title_cols else {}),
            **dict(
                (key, value)
                for key, value in zip(
                    ("fit_to_pages_wide", "fit_to_pages_tall"),
                    data.fit_to_pages,
                    strict=True,
                )
                if value is not None and value > 0
            ),
        }
        # Chỉ kiểm phần đáp án khác đề: phần giống nhau (lề theo máy in của trang mới…) không phải bài tập
        if before is not None:
            same = {
                "orientation": before.orientation == data.orientation,
                "center_horizontally": before.center_horizontally == data.center_horizontally,
                "margins_cm": before.margins_cm == data.margins_cm,
                "paper_size": before.paper_size == data.paper_size,
                "print_area": before.print_area == data.print_area,
                "print_area_cleared": before.print_area == data.print_area,
                "title_rows": before.title_rows == data.title_rows,
                "title_cols": before.title_cols == data.title_cols,
                "fit_to_pages_wide": before.fit_to_pages[0] == data.fit_to_pages[0],
                "fit_to_pages_tall": before.fit_to_pages[1] == data.fit_to_pages[1],
            }
            fields = {key: value for key, value in fields.items() if not same[key]}
        return [{"type": "page_setup", **fields}, *texts] if fields else texts
    if kind == ChangeKind.CHART:
        return [
            {
                "type": "chart",
                "chart_types": [chart.chart_type],
                "has_title": bool(chart.title),
                **({"title_contains": chart.title[:100]} if chart.title else {}),
            }
            for chart in sheet.charts
            if chart.chart_type != "other"
        ]
    if kind == ChangeKind.FREEZE_PANES:
        frozen = sheet.frozen
        rows, cols = (frozen.rows, frozen.cols) if frozen else (0, 0)
        return [{"type": "freeze_panes", "frozen_rows": rows, "frozen_cols": cols}]
    if kind == ChangeKind.DEFINED_NAME:
        name, _, refers_to = (change.after or change.before).partition(" = ")
        if not change.after:
            return [{"type": "defined_name", "name": name, "exists": False}]
        target = name_target(refers_to)
        return [{"type": "defined_name", "name": name, **({"range": str(target[1])} if target else {})}]
    if kind == ChangeKind.TABLE:
        return _table_checks(change, sheet)
    if kind == ChangeKind.PIVOT:
        return _pivot_checks(change, starter.sheets[change.sheet], sheet)
    if not address:
        return []
    if kind in {ChangeKind.ROW_HIDDEN, ChangeKind.COL_HIDDEN}:
        axis = "rows" if kind == ChangeKind.ROW_HIDDEN else "cols"
        return [{"type": "row_col_hidden", axis: address, "hidden": change.after == "ẩn"}]
    if kind in {ChangeKind.ROW_HEIGHT, ChangeKind.COL_WIDTH}:
        axis = "rows" if kind == ChangeKind.ROW_HEIGHT else "cols"
        key = address.split(":")[0]
        size = sheet.row_heights.get(int(key)) if axis == "rows" else sheet.col_widths.get(key)
        return [{"type": "row_col_size", axis: address, "equals": size}] if size and size > 0 else []
    base = {"range": address}
    if kind == ChangeKind.MERGED:
        return [{**base, "type": "merged", "merged": address in sheet.merged}]
    if kind == ChangeKind.BORDER:
        return [{**base, "type": "border", "sides": ["outline", "inside"], "match_solution": True}]
    if kind == ChangeKind.VALUE:
        if _is_free_answer(change.sheet, address, starter, solution):
            return [{**base, "type": "answered"}]
        return [{**base, "type": "value_equals", "expected": {"from": "solution"}}]
    if kind == ChangeKind.FORMULA:
        same_value: Check = {**base, "type": "value_equals", "expected": {"from": "solution"}}
        return [
            {**base, "type": "is_formula"},
            *([] if _depends_on_filter(change.sheet, address, starter, solution) else [same_value]),
            *_formula_candidates(sheet, address, defined_words(solution)),
        ]
    if kind not in {ChangeKind.FONT, ChangeKind.FILL, ChangeKind.NUMBER_FORMAT, ChangeKind.ALIGNMENT}:
        return []
    target = parse_range(address)
    values = {getattr(cell, kind.value) for _, cell in sheet.iter_cells(target)}
    if len(values) != 1 or (value := next(iter(values))) is None:
        return []
    if kind == ChangeKind.FONT:
        return [{**base, "type": kind.value, **asdict(value)}]
    if kind == ChangeKind.FILL:
        return [{**base, "type": kind.value, "color": value.color}] if value.color else []
    if kind == ChangeKind.NUMBER_FORMAT:
        return [
            {
                **base,
                "type": kind.value,
                "categories": [value.category],
                "thousands_separator": value.thousands_separator,
                **({"decimals": value.decimals} if value.decimals is not None else {}),
                **({"date_pattern": value.date_pattern} if value.date_pattern else {}),
                **({"match_solution": True} if _shows_text(value) else {}),
            }
        ]
    return [
        {
            **base,
            "type": kind.value,
            "wrap_text": value.wrap_text,
            **({"horizontal": [value.horizontal]} if value.horizontal not in {"fill", "distributed"} else {}),
            **({"vertical": [value.vertical]} if value.vertical != "distributed" else {}),
        }
    ]


def _shows_text(info: NumberFormatInfo) -> bool:
    """Định dạng số có ký hiệu tiền, chữ đơn vị, dấu ngăn hoặc màu: phải so phần đó với đáp án."""
    dated = info.category in {"general", "text", "date", "time", "fraction", "scientific"}
    return not dated and not display_text(info.code).plain


def defined_words(workbook: WorkbookSnapshot) -> list[str]:
    """Tên vùng và tên Excel Table, đúng chữ đã đặt (công thức trong snapshot viết hoa tên)."""
    tables = [table.name for sheet in workbook.sheets.values() for table in sheet.tables]
    return [*(workbook.names or {}), *tables]


def _formula_candidates(sheet: SheetSnapshot, address: str, defined: Iterable[str]) -> list[Check]:
    """Ba mức chặt cho ô công thức của đáp án (GĐ5 bước 5.5), giảng viên chọn mức muốn kiểm:

    1. `formula_uses_function`: dùng đúng hàm chính (hàm ngoài cùng của ô đầu, mọi ô cùng hàm);
    2. `formula_consistent`: vùng nhiều ô có cùng công thức R1C1 (được sao chép);
    3. `formula_arguments`: đúng từng tham số như ô đầu (vùng giữ nguyên dấu $ của đáp án, biểu thức, hàm
       con lồng nhau).
    """
    cells = list(sheet.iter_cells(parse_range(address)))
    formulas = [
        (where, restore_names(cell.formula, defined), cell.formula_r1c1)
        for where, cell in cells
        if cell.formula
    ]
    if not formulas or len(formulas) != len(cells):
        return []
    try:
        mains = [function_calls(formula)[:1] for _, formula, _ in formulas]
    except FormulaError:
        return []
    names = {calls[0].name for calls in mains if calls}
    if len(names) != 1 or any(not calls for calls in mains):
        return []
    (name,) = names
    copied = len(formulas) > 1 and len({r1c1 for _, _, r1c1 in formulas}) == 1
    out: list[Check] = [
        {
            "range": address,
            "type": "formula_uses_function",
            "functions": [name],
            "description": f"Mức 1: dùng hàm {name}.",
        }
    ]
    if copied:
        out.append(
            {
                "range": address,
                "type": "formula_consistent",
                "description": "Mức 2: sao chép công thức đồng nhất.",
            }
        )
    arguments = _expected_arguments(mains[0][0].arguments)
    if arguments:
        first = formulas[0][0]
        out.append(
            {
                "range": address if copied or len(formulas) == 1 else first,
                "type": "formula_arguments",
                "function": name,
                "arguments": arguments,
                "description": f"Mức 3: đúng từng tham số như {formulas[0][1]}.",
            }
        )
    return out


def _expected_arguments(arguments: Any) -> list[Check]:
    """Tham số mong đợi theo ô đầu: vùng (giữ $), hằng, biểu thức, hàm con (đệ quy, GĐ5 bước 5.8)."""
    out: list[Check] = []
    for position, argument in enumerate(arguments, start=1):
        if argument.kind == "reference":
            item: Check = {"position": position, "range": argument.text.upper()}
            if "$" in argument.text:
                item["absolute"] = True
            out.append(item)
        elif argument.kind in {"number", "string", "boolean"}:
            out.append({"position": position, "value": _literal(argument.text, argument.kind)})
        elif argument.kind == "expression":
            out.append({"position": position, "expression": argument.text})
        elif argument.kind == "call" and argument.calls[0].complete:
            inner = argument.calls[0]
            out.append(
                {
                    "position": position,
                    "call": {"function": inner.name, "arguments": _expected_arguments(inner.arguments)},
                }
            )
    return out


def _literal(text: str, kind: str) -> Any:
    if kind == "boolean":
        return text.upper() == "TRUE"
    if kind == "string":
        return text[1:-1].replace('""', '"')
    number = float(text.rstrip("%"))
    return int(number) if number.is_integer() and "." not in text else number


def kept_format_check(change: Change, starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> Check | None:
    """Định dạng số đáp án chỉ khác đề ở phần điều kiện không phân biệt được (ký hiệu tiền tệ…):
    điều kiện đạt sẵn trên đề, vẫn cần để bắt bài làm xóa mất định dạng."""
    if change.kind != ChangeKind.NUMBER_FORMAT:
        return None
    for candidate in _candidates(change, starter, solution):
        check = {**candidate, "sheet": change.sheet}
        try:
            if (
                valid_step_check(check)
                and run_check(check, CheckContext(solution, change.sheet, starter, solution)).passed
            ):
                return check
        except SnapshotMissingError:
            continue
    return None


def suggest_checks(change: Change, starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> list[Check]:
    """Chỉ đề xuất điều kiện đạt trên đáp án và có kết quả chưa đạt rõ ràng trên file đề."""
    result = []
    for candidate in _candidates(change, starter, solution):
        check = {**candidate, "sheet": change.sheet}
        if not valid_step_check(check):
            continue
        try:
            before = run_check(check, CheckContext(starter, change.sheet, starter, solution))
            after = run_check(check, CheckContext(solution, change.sheet, starter, solution))
        except SnapshotMissingError:
            continue
        if after.passed and before.status == CheckStatus.FAILED:
            result.append(check)
    return result
