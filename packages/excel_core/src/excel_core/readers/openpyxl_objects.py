"""Đọc các đối tượng theo sheet bằng openpyxl: bộ lọc, thiết lập trang in, biểu đồ (T2.3 đã thử)."""

import logging
import re
import zipfile
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

from openpyxl.pivot.table import PivotField, RowColField, TableDefinition
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.xml.constants import SHEET_MAIN_NS
from openpyxl.xml.functions import fromstring

from excel_core.address import area_text, cell_address, parse_area, parse_range, split_sheet_reference
from excel_core.names import is_user_name, normalize_refers_to
from excel_core.pivot import FILE_FUNCTIONS, olap_field, olap_measure, range_source
from excel_core.snapshot import (
    AutoFilterInfo,
    ChartInfo,
    ChartSeriesInfo,
    FrozenPanes,
    PageSetupInfo,
    PivotInfo,
    PivotValue,
    TableInfo,
)

logger = logging.getLogger(__name__)

CM_PER_INCH = 2.54
_WHOLE_LINES = re.compile(r"!(\$?[A-Z]{1,3}:\$?[A-Z]{1,3}|\$?\d+:\$?\d+)(?=,|$)")
PAPER_SIZES = {1: "letter", 5: "legal", 8: "A3", 9: "A4", 11: "A5"}
_OPERATORS = {
    None: "",
    "equal": "",
    "notEqual": "<>",
    "lessThan": "<",
    "lessThanOrEqual": "<=",
    "greaterThan": ">",
    "greaterThanOrEqual": ">=",
}
_CHART_TYPES = {
    "LineChart": "line",
    "LineChart3D": "line",
    "PieChart": "pie",
    "PieChart3D": "pie",
    "ProjectedPieChart": "pie",
    "DoughnutChart": "doughnut",
    "AreaChart": "area",
    "AreaChart3D": "area",
    "ScatterChart": "scatter",
}
_HEADER_FOOTER_PARTS = ("left", "center", "right")


def _criterion(text: object) -> str:
    """Tiêu chí lọc chuẩn hóa: bỏ dấu "=" đầu như COM trả (T2.3)."""
    value = str(text).strip()
    return value[1:] if value.startswith("=") and not value.startswith("==") else value


def _filter_criteria(column: object) -> tuple[str, ...]:
    criteria: list[str] = []
    filters = getattr(column, "filters", None)
    if filters is not None:
        criteria += [_criterion(v) for v in filters.filter]
        if filters.blank:
            criteria.append("(blank)")
    custom = getattr(column, "customFilters", None)
    if custom is not None:
        for item in custom.customFilter:
            criteria.append(_OPERATORS.get(item.operator, item.operator or "") + _criterion(item.val))
    top10 = getattr(column, "top10", None)
    if top10 is not None:
        criteria.append(
            f"{'bottom' if not top10.top else 'top'}{int(top10.val)}{'%' if top10.percent else ''}"
        )
    dynamic = getattr(column, "dynamicFilter", None)
    if dynamic is not None:
        criteria.append(f"dynamic:{dynamic.type}")
    return tuple(criteria)


def read_autofilter(ws_formulas: Worksheet, ws_values: Worksheet) -> AutoFilterInfo | None:
    """Bộ lọc của sheet (hoặc của bảng đầu tiên có lọc). Cột theo tiêu đề (quy tắc code 2.3 mục 9)."""
    auto_filter = ws_formulas.auto_filter
    if not auto_filter.ref:
        auto_filter = next(
            (t.autoFilter for t in ws_formulas.tables.values() if t.autoFilter is not None), None
        )
        if auto_filter is None or not auto_filter.ref:
            return None
    rng = parse_range(auto_filter.ref)
    columns = {}
    for column in auto_filter.filterColumn:
        col = rng.min_col + int(column.colId)
        header = ws_values.cell(rng.min_row, col).value
        title = str(header).strip() if header not in (None, "") else cell_address(col, rng.min_row)
        columns[title] = _filter_criteria(column)
    return AutoFilterInfo(str(rng), columns)


def read_tables(ws: Worksheet) -> tuple[TableInfo, ...]:
    """Các Excel Table của trang, theo vị trí từ trên xuống."""
    tables = [
        TableInfo(
            name=table.displayName or table.name,
            range=str(parse_range(table.ref)),
            totals_row=bool(table.totalsRowCount),
            style=(table.tableStyleInfo.name or None) if table.tableStyleInfo else None,
        )
        for table in ws.tables.values()
    ]
    return sort_tables(tables)


def _source_by_name(book: Workbook, name: str) -> str:
    """Nguồn của PivotTable ghi bằng tên Table hoặc tên vùng → "Bài 02!B8:D21"; không thấy thì giữ tên."""
    for ws in book.worksheets:
        for table in ws.tables.values():
            if (table.displayName or table.name).casefold() == name.casefold():
                return range_source(ws.title, without_totals(table.ref, totals=bool(table.totalsRowCount)))
    for key, defined in book.defined_names.items():
        if key.casefold() == name.casefold():
            return normalize_refers_to(defined.attr_text or "")
    return name


def without_totals(address: str, *, totals: bool) -> str:
    area = parse_range(address)
    return str(replace(area, max_row=area.max_row - 1) if totals else area)


def read_pivots(book: Workbook, ws: Worksheet) -> tuple[PivotInfo, ...]:
    """Các PivotTable của trang, theo vị trí từ trên xuống."""
    return sort_tables(_pivot(book, table) for table in ws._pivots)


def _pivot(book: Workbook, table: TableDefinition) -> PivotInfo:
    cache = table.cache
    names = [field.name for field in cache.cacheFields]
    sheet_source = cache.cacheSource.worksheetSource
    olap = cache.cacheSource.type == "external"
    source = None
    if not olap and sheet_source is not None:
        if sheet_source.ref and sheet_source.sheet:
            source = range_source(sheet_source.sheet, sheet_source.ref)
        elif sheet_source.name:
            source = _source_by_name(book, sheet_source.name)

    def label(index: int) -> str:
        return olap_field(names[index]) if olap else names[index]

    def axis(fields: Iterable[RowColField]) -> tuple[str, ...]:
        return tuple(label(field.x) for field in fields if field.x is not None and field.x >= 0)

    values = []
    for item in table.dataFields:
        function = FILE_FUNCTIONS.get(item.subtotal, item.subtotal)
        name = names[item.fld]
        if olap:
            name, function = olap_measure(name)
        values.append(PivotValue(name, function, (item.name or name).strip()))
    row_fields = [table.pivotFields[field.x] for field in table.rowFields if field.x >= 0]
    style = table.pivotTableStyleInfo
    return PivotInfo(
        name=table.name,
        range=str(parse_range(table.location.ref)),
        source=source,
        rows=axis(table.rowFields),
        columns=axis(table.colFields),
        filters=tuple(label(field.fld) for field in table.pageFields),
        values=tuple(values),
        layout=pivot_layout(outline=row_fields[0].outline, compact=row_fields[0].compact)
        if row_fields
        else None,
        subtotals=pivot_subtotals(
            [(_has_subtotal(field), bool(field.outline and field.subtotalTop)) for field in row_fields]
        ),
        total_row=bool(table.rowGrandTotals),  # trong file: dòng tổng ở cuối; COM gọi ngược lại (ColumnGrand)
        total_col=bool(table.colGrandTotals),
        style=(style.name or None) if style else None,
        banded_rows=bool(style and style.showRowStripes),
    )


_SUBTOTALS = (
    "defaultSubtotal",
    "sumSubtotal",
    "countASubtotal",
    "avgSubtotal",
    "maxSubtotal",
    "minSubtotal",
    "productSubtotal",
    "countSubtotal",
    "stdDevSubtotal",
    "stdDevPSubtotal",
    "varSubtotal",
    "varPSubtotal",
)


def _has_subtotal(field: PivotField) -> bool:
    return any(getattr(field, name) for name in _SUBTOTALS)


def pivot_layout(*, outline: bool, compact: bool) -> str:
    if not outline:
        return "tabular"
    return "compact" if compact else "outline"


def pivot_subtotals(fields: list[tuple[bool, bool]]) -> str | None:
    """Từ (có dòng tổng nhóm, dòng đó ở đầu nhóm) của các trường ở hàng, từ ngoài vào trong. Trường trong cùng
    không có dòng tổng nhóm nên không xét."""
    outer = fields[:-1]
    if not outer:
        return None
    shown = [top for has, top in outer if has]
    if not shown:
        return "none"
    return "top" if shown[0] else "bottom"


def sort_tables[T: (TableInfo, PivotInfo)](tables: Iterable[T]) -> tuple[T, ...]:
    def corner(table: T) -> tuple[int, int]:
        area = parse_range(table.range)
        return area.min_row, area.min_col

    return tuple(sorted(tables, key=corner))


def read_print_areas(path: Path | str) -> dict[int, str]:
    """Vùng in theo cả cột hoặc cả dòng ("B:I"), theo thứ tự trang tính trong file.

    openpyxl bỏ hẳn vùng in kiểu này khi mở file (chỉ cảnh báo "Print area cannot be set"), nên phải đọc
    thẳng tên `_xlnm.Print_Area` trong workbook.xml.
    """
    with zipfile.ZipFile(path) as package:
        try:
            root = fromstring(package.read("xl/workbook.xml"))
        except KeyError:
            return {}
    found = {}
    for item in root.iter(f"{{{SHEET_MAIN_NS}}}definedName"):
        index = item.get("localSheetId")
        match = _WHOLE_LINES.search(item.text or "")
        if item.get("name") == "_xlnm.Print_Area" and index is not None and match:
            found[int(index)] = match[1].replace("$", "")
    return found


def _print_area(ws: Worksheet, whole_lines: str | None) -> str | None:
    area = ws.print_area
    if not area:
        return whole_lines and area_text(parse_area(whole_lines))
    first = area.split(",")[0] if isinstance(area, str) else area[0]
    return area_text(parse_area(split_sheet_reference(first)[1]))


def _lines(text: str | None) -> str | None:
    return text.replace("$", "") if text else None


def _fit_to_pages(ws: Worksheet) -> tuple[int | None, int | None]:
    properties = ws.sheet_properties.pageSetUpPr
    if properties is None or not properties.fitToPage:
        return None, None
    wide, tall = ws.page_setup.fitToWidth, ws.page_setup.fitToHeight
    # Trong file, 0 là "tự động" (không ép); bỏ trống là mặc định 1 trang
    return (1 if wide is None else (int(wide) or None)), (1 if tall is None else (int(tall) or None))


def _header_footer(ws: Worksheet) -> dict[str, str]:
    parts = {}
    for kind, item in (("header", ws.oddHeader), ("footer", ws.oddFooter)):
        for position in _HEADER_FOOTER_PARTS:
            text = getattr(item, position).text
            if text:
                parts[f"{kind}_{position}"] = text
    return parts


def read_page_setup(ws: Worksheet, whole_lines_area: str | None = None) -> PageSetupInfo:
    """`whole_lines_area`: vùng in theo cả cột/dòng của trang này, từ `read_print_areas`."""
    setup, margins = ws.page_setup, ws.page_margins
    paper = PAPER_SIZES.get(int(setup.paperSize)) if setup.paperSize else None
    return PageSetupInfo(
        orientation="landscape" if setup.orientation == "landscape" else "portrait",
        paper_size=paper,
        margins_cm=tuple(  # type: ignore[arg-type]
            round(float(m) * CM_PER_INCH, 2)
            for m in (margins.top, margins.bottom, margins.left, margins.right)
        ),
        fit_to_pages=_fit_to_pages(ws),
        center_horizontally=bool(ws.print_options.horizontalCentered),
        print_area=_print_area(ws, whole_lines_area),
        header_footer=_header_footer(ws),
        title_rows=_lines(ws.print_title_rows),
        title_cols=_lines(ws.print_title_cols),
    )


def read_names(wb: Workbook) -> dict[str, str]:
    """Tên vùng đang hiện trong Name Manager → nơi trỏ tới."""
    found = {name: item for name, item in wb.defined_names.items()}
    for ws in wb.worksheets:
        found |= {f"{ws.title}!{name}": item for name, item in ws.defined_names.items()}
    return {
        name: normalize_refers_to(item.attr_text or "")
        for name, item in found.items()
        if not item.hidden and is_user_name(name)
    }


def read_frozen(ws: Worksheet) -> FrozenPanes | None:
    """Cố định khung. Trang đang cuộn lúc cố định thì khung bắt đầu từ ô trên cùng bên trái đang thấy
    (`topLeftCell`), nên dòng khóa cuối là dòng đầu của khung cộng số dòng của khung."""
    view = ws.sheet_view
    pane = view.pane
    if pane is None or pane.state not in ("frozen", "frozenSplit"):
        return None
    first = parse_range(view.topLeftCell or "A1")
    rows, cols = int(pane.ySplit or 0), int(pane.xSplit or 0)
    return FrozenPanes(first.min_row - 1 + rows if rows else 0, first.min_col - 1 + cols if cols else 0)


def _chart_type(chart: object) -> str:
    name = type(chart).__name__
    if name in ("BarChart", "BarChart3D"):
        return "bar" if getattr(chart, "barDir", "col") == "bar" else "column"
    return _CHART_TYPES.get(name, "other")


def _ref(reference: object) -> str | None:
    formula = getattr(reference, "f", None)
    if not formula:
        return None
    sheet, address = split_sheet_reference(formula)
    return f"{sheet}!{address}" if sheet else address


def _series_ref(source: object) -> str | None:
    """Tham chiếu của tx / cat / val (numRef, strRef hoặc multiLvlStrRef)."""
    if source is None:
        return None
    for attr in ("numRef", "strRef", "multiLvlStrRef"):
        ref = _ref(getattr(source, attr, None))
        if ref:
            return ref
    return None


def _cached_text(source: object) -> str | None:
    cache = getattr(getattr(source, "strRef", None), "strCache", None)
    points = getattr(cache, "pt", None)
    return str(points[0].v) if points else None


def _chart_title(chart: object) -> str | None:
    title = getattr(chart, "title", None)
    if title is None:
        return None
    rich = getattr(getattr(title, "tx", None), "rich", None)
    if rich is not None:
        return "".join(run.t for paragraph in rich.p for run in (paragraph.r or []))
    linked = _cached_text(getattr(title, "tx", None))
    if linked is not None:
        return linked
    # Có tiêu đề nhưng không ghi chữ: Excel tự lấy tên chuỗi dữ liệu duy nhất
    series = list(getattr(chart, "series", []))
    return (_cached_text(series[0].tx) or "") if len(series) == 1 else ""


def read_charts(ws: Worksheet) -> tuple[ChartInfo, ...]:
    charts = []
    for chart in ws._charts:  # openpyxl chỉ cho truy cập qua thuộc tính nội bộ này
        series = tuple(
            ChartSeriesInfo(
                name_ref=_series_ref(s.tx),
                categories_ref=_series_ref(s.cat) or _series_ref(getattr(s, "xVal", None)),
                values_ref=_series_ref(s.val) or _series_ref(getattr(s, "yVal", None)),
            )
            for s in chart.series
        )
        charts.append(ChartInfo(_chart_type(chart), _chart_title(chart), series))
    return tuple(charts)
