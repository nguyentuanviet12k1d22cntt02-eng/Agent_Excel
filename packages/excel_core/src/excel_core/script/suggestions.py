"""Suy ra điều kiện soạn bài từ khác biệt giữa hai workbook, rồi kiểm lại bằng bộ chấm."""

import re
from dataclasses import asdict
from typing import Any

from excel_core.address import parse_range
from excel_core.checks import CheckContext, CheckStatus, run_check
from excel_core.diff import Change, ChangeKind
from excel_core.script.schema import valid_step_check
from excel_core.snapshot import SnapshotMissingError, WorkbookSnapshot

type Check = dict[str, Any]


def _candidates(change: Change, solution: WorkbookSnapshot) -> list[Check]:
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
            {**base, "column": name, "criteria": list(values)} for name, values in data.columns.items()
        ] or [base]
    if kind == ChangeKind.PAGE_SETUP and sheet.page_setup:
        data = sheet.page_setup
        return [
            {
                "type": "page_setup",
                "orientation": data.orientation,
                "center_horizontally": data.center_horizontally,
                "margins_cm": dict(zip(("top", "bottom", "left", "right"), data.margins_cm, strict=True)),
                **({"paper_size": data.paper_size} if data.paper_size else {}),
                **({"print_area": data.print_area} if data.print_area else {}),
                **dict(
                    (key, value)
                    for key, value in zip(
                        ("fit_to_pages_wide", "fit_to_pages_tall"),
                        data.fit_to_pages,
                        strict=True,
                    )
                    if value is not None and value > 0
                ),
            },
        ]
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
        return [{**base, "type": "value_equals", "expected": {"from": "solution"}}]
    if kind == ChangeKind.FORMULA:
        return [
            {**base, "type": "is_formula"},
            {**base, "type": "value_equals", "expected": {"from": "solution"}},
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


def suggest_checks(change: Change, starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> list[Check]:
    """Chỉ đề xuất điều kiện đạt trên đáp án và có kết quả chưa đạt rõ ràng trên file đề."""
    result = []
    for candidate in _candidates(change, solution):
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
