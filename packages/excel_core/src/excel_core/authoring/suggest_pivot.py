"""Gợi ý bước cho PivotTable: mỗi điều kiện (script.suggestions.pivot_checks) là một việc riêng trên Ribbon.

Trả về lời và khối chưa có id; suggest.py ghép thành bước.
"""

from dataclasses import dataclass, field
from typing import Any

type Json = dict[str, Any]

FUNCTION_NAMES = {
    "sum": "Sum",
    "count": "Count",
    "average": "Average",
    "max": "Max",
    "min": "Min",
    "product": "Product",
    "count_numbers": "Count Numbers",
    "stdev": "StdDev",
    "stdevp": "StdDevp",
    "var": "Var",
    "varp": "Varp",
    "distinct_count": "Distinct Count",
}
_AREAS = (("filter_fields", "Filters"), ("column_fields", "Columns"), ("row_fields", "Rows"))
_LAYOUTS = {
    "compact": ("PivotTableLayoutShowInCompactForm", "Show in Compact Form"),
    "outline": ("PivotTableLayoutShowInOutlineForm", "Show in Outline Form"),
    "tabular": ("PivotTableLayoutShowInTabularForm", "Show in Tabular Form"),
}
_SUBTOTALS = {
    "none": ("PivotTableSubtotalsDoNotShow", "Do Not Show Subtotals"),
    "bottom": ("PivotTableSubtotalsOnBottom", "Show all Subtotals at Bottom of Group"),
    "top": ("PivotTableSubtotalsOnTop", "Show all Subtotals at Top of Group"),
}
# (dòng tổng ở cuối bảng, cột tổng bên phải) → mục menu Grand Totals
_TOTALS = {
    (False, False): ("PivotTableGrandTotalsOffForRowsAndColumns", "Off for Rows and Columns"),
    (True, True): ("PivotTableGrandTotalsOnForRowsAndColumns", "On for Rows and Columns"),
    (False, True): ("PivotTableGrandTotalsOnForRowsOnly", "On for Rows Only"),
    (True, False): ("PivotTableGrandTotalsOnForColumnsOnly", "On for Columns Only"),
}


@dataclass
class PivotPlan:
    title: str
    text: str
    target: str  # vùng khoanh, chọn trước khi thao tác
    target_label: str
    blocks: list[Json] = field(default_factory=list)


def style_name(style: str) -> str:
    """ "PivotStyleLight16" → "Light 16", như tên Excel hiện khi rê chuột."""
    for group in ("Light", "Medium", "Dark"):
        number = style.removeprefix(f"PivotStyle{group}")
        if number != style and number.isdigit():
            return f"{group} {number}"
    return style


def _button(control: str, label: str, instruction: str, tab: str = "TabPivotTableToolsDesign") -> Json:
    return {"kind": "ribbon", "tab": tab, "control": control, "label": label, "instruction": instruction}


def _menu(control: str, label: str, item: tuple[str, str]) -> list[Json]:
    return [
        _button(control, label, f"Thẻ Design, nhóm Layout: bấm {label}."),
        _button(item[0], item[1], f"Trong menu, chọn {item[1]}."),
    ]


def _notice(text: str) -> Json:
    return {"kind": "notice", "text": text}


def pivot_plan(check: Json, *, columns: bool, total_col: bool) -> PivotPlan:
    """`columns`: bảng có trường ở cột. `total_col`: cột tổng của đáp án, để chọn đúng mục Grand Totals."""
    place = check["range"]
    inside = "một ô trong PivotTable"
    if check.get("exists") is False:
        note = "Thẻ PivotTable Analyze, bấm Select, Entire PivotTable, rồi nhấn phím Delete."
        return PivotPlan("Xóa PivotTable", f"Xóa PivotTable ở {place}.", place, inside, [_notice(note)])
    if "source" in check:
        return _create_plan(check, place)
    if "values" in check and any("label" in value for value in check["values"]):
        names = [f"“{v['field']}” hiện là “{v['label']}”" for v in check["values"] if "label" in v]
        note = (
            "Bấm đúp vào tiêu đề số liệu trong bảng để mở Value Field Settings, gõ tên vào ô Custom Name "
            "rồi bấm OK."
        )
        same = [v["field"] for v in check["values"] if v.get("label", "").casefold() == v["field"].casefold()]
        if same:
            note += " Excel không cho tên trùng tên cột của dữ liệu: thêm một khoảng trắng ở cuối."
        return PivotPlan(
            "Đặt tên hiển thị cho số liệu",
            f"Đổi tên hiển thị của số liệu trong PivotTable: {', '.join(names)}.",
            place,
            inside,
            [_notice(note)],
        )
    if check.keys() & {"row_fields", "column_fields", "filter_fields", "values"}:
        return _fields_plan(check, place)
    if "layout" in check:
        item = _LAYOUTS[check["layout"]]
        return PivotPlan(
            "Đổi kiểu trình bày PivotTable",
            f"Đổi Report Layout của PivotTable sang {item[1]}.",
            place,
            inside,
            _menu("PivotTableLayoutReportLayout", "Report Layout", item),
        )
    if "subtotals" in check:
        item = _SUBTOTALS[check["subtotals"]]
        text = {
            "none": "Tắt dòng tổng của từng nhóm.",
            "top": "Hiện dòng tổng của từng nhóm ở đầu nhóm.",
            "bottom": "Hiện dòng tổng của từng nhóm ở cuối nhóm.",
        }[check["subtotals"]]
        blocks = _menu("PivotTableLayoutSubtotals", "Subtotals", item)
        return PivotPlan("Đặt dòng tổng của từng nhóm", text, place, inside, blocks)
    if check.keys() & {"total_row", "total_col"}:
        return _totals_plan(check, place, inside, columns=columns, total_col=total_col)
    if "banded_rows" in check:
        turn_on = check["banded_rows"]
        mark = "đánh dấu" if turn_on else "bỏ dấu"
        note = f"Thẻ Design, nhóm PivotTable Style Options: {mark} Banded Rows."
        return PivotPlan(
            "Bật kẻ sọc dòng" if turn_on else "Tắt kẻ sọc dòng",
            f"{'Bật' if turn_on else 'Tắt'} chế độ Banded Rows của PivotTable.",
            place,
            inside,
            [_button("TableStyleBandedRows", "Banded Rows", note)],
        )
    if "style" in check:
        name = style_name(check["style"])
        note = f"Thẻ Design, nhóm PivotTable Styles: mở danh sách kiểu, chọn {name}."
        blocks = [_button("PivotTableStylesGallery", "PivotTable Styles", note)]
        return PivotPlan(
            "Chọn kiểu cho PivotTable", f"Đổi kiểu PivotTable sang {name}.", place, inside, blocks
        )
    note = f"Thẻ PivotTable Analyze, ô PivotTable Name bên trái: gõ {check['name']} rồi nhấn Enter."
    blocks = [_button("PivotTableName", "ô PivotTable Name", note, "TabPivotTableToolsOptions")]
    text = f"Đặt tên PivotTable là {check['name']}."
    return PivotPlan(f"Đặt tên PivotTable {check['name']}", text, place, inside, blocks)


def _create_plan(check: Json, place: str) -> PivotPlan:
    def dialog(control: str, note: str) -> Json:
        return {"kind": "dialog", "dialog": "CreatePivotTable", "control": control, "instruction": note}

    button = "Thẻ Insert, nhóm Tables: bấm PivotTable (nửa trên của nút)."
    other = check.get("source_sheet")
    # Dữ liệu ở trang khác: đứng ở ô đặt báo cáo rồi chọn vùng nguồn trong hộp thoại, để bước không nhảy trang
    pick_source = f"Bấm vào ô Table/Range, mở trang {other} rồi quét vùng {check['source']}."
    blocks = [
        _button("InsertPivotTableDropdown", "PivotTable", button, "TabInsert"),
        *([dialog("range", pick_source)] if other else []),
        dialog("existing_sheet", "Chọn Existing Worksheet để đặt báo cáo ở trang đang có."),
        dialog("location", f"Bấm vào ô Location rồi bấm ô {place} trên trang tính."),
        dialog("ok", "Bấm OK."),
    ]
    where = f"{check['source']} ở trang {other}" if other else check["source"]
    text = f"Tạo PivotTable từ vùng dữ liệu {where}, đặt ở ô {place}."
    if other:
        return PivotPlan("Tạo PivotTable", text, place, "ô đặt PivotTable", blocks)
    return PivotPlan("Tạo PivotTable", text, check["source"], "vùng dữ liệu, kể cả dòng tiêu đề", blocks)


def _fields_plan(check: Json, place: str) -> PivotPlan:
    parts = []
    for key, area in _AREAS:
        if key in check:
            names = " rồi ".join(f"“{name}”" for name in check[key])
            parts.append(f"{names} vào ô {area}" if names else f"để trống ô {area}")
    if values := check.get("values"):
        parts.append(" rồi ".join(f"“{value['field']}”" for value in values) + " vào ô Values")
    blocks = [
        _notice(
            "Khung PivotTable Fields ở bên phải: kéo tên trường xuống các ô Filters, Columns, Rows, Values. "
            "Không thấy khung thì bấm một ô trong PivotTable."
        )
    ]
    grouped = [name for key, _ in _AREAS for name in check.get(key, ()) if name.startswith("Months (")]
    if grouped:
        blocks.append(_notice("Kéo cột ngày vào thì Excel tự gom theo tháng; chỉ giữ trường Months."))
    others = [v for v in values or () if v.get("function", "sum") != "sum"]
    if others:
        names = ", ".join(f"“{v['field']}” tính {FUNCTION_NAMES[v['function']]}" for v in others)
        blocks.append(
            _notice(f"Bấm mũi tên cạnh số liệu, chọn Value Field Settings, chọn cách tính: {names}.")
        )
    text = f"Đưa trường vào PivotTable: {'; '.join(parts)}."
    return PivotPlan("Đưa trường vào PivotTable", text, place, "một ô trong PivotTable", blocks)


def _totals_plan(check: Json, place: str, inside: str, *, columns: bool, total_col: bool) -> PivotPlan:
    row = check.get("total_row", True)
    # Không có trường ở cột thì không có cột tổng: bật thì chọn mục bật cả hai cho dễ
    col = total_col if columns else row
    changes = []
    names = {"total_row": "dòng Grand Total ở cuối bảng", "total_col": "cột Grand Total bên phải"}
    for key, name in names.items():
        if key in check:
            changes.append(f"{'hiện' if check[key] else 'tắt'} {name}")
    text = " và ".join(changes)
    return PivotPlan(
        "Đặt tổng chung của PivotTable",
        f"{text[0].upper()}{text[1:]}.",
        place,
        inside,
        _menu("PivotTableLayoutGrandTotals", "Grand Totals", _TOTALS[row, col]),
    )
