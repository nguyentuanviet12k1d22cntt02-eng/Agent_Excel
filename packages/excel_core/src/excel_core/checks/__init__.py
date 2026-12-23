"""Bộ kiểm tra điều kiện kiểm chứng, mỗi loại điều kiện một module (T4.4).

Danh mục: docs/thiet-ke/danh-muc-dieu-kien.md. Cùng một bộ điều kiện chạy ở Backend (trên file, openpyxl) và
Desktop (trên Excel đang chạy, COM), vì cả hai cùng đưa vào snapshot đã chuẩn hóa.
"""

import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from types import ModuleType

from excel_core.checks import (
    actions_done,
    alignment,
    answered,
    autofilter,
    border,
    chart,
    data_unchanged,
    defined_name,
    dialog_opened,
    excel_table,
    fill,
    font,
    formula_arguments,
    formula_consistent,
    formula_matches_r1c1,
    formula_uses_function,
    freeze_panes,
    header_footer,
    header_footer_empty,
    is_formula,
    layout_matches,
    learner_answer,
    merged,
    number_format,
    observation_only,
    page_setup,
    pivot_table,
    printed_to_pdf,
    range_selected,
    row_col_hidden,
    row_col_size,
    sheet_exists,
    sorted_by,
    value_equals,
    value_type,
    visible_rows,
)
from excel_core.checks.base import (
    CheckContext,
    CheckResult,
    CheckSpec,
    CheckSpecError,
    CheckStatus,
    MissingReferenceError,
    PrintJob,
    Read,
    Source,
)
from excel_core.snapshot import ReadRequest, SnapshotMissingError, merge_requests

_MODULES: tuple[ModuleType, ...] = (
    value_equals,
    value_type,
    answered,
    data_unchanged,
    is_formula,
    formula_uses_function,
    formula_consistent,
    formula_matches_r1c1,
    formula_arguments,
    number_format,
    alignment,
    font,
    fill,
    border,
    merged,
    row_col_hidden,
    row_col_size,
    layout_matches,
    sheet_exists,
    freeze_panes,
    defined_name,
    excel_table,
    pivot_table,
    autofilter,
    visible_rows,
    sorted_by,
    page_setup,
    header_footer,
    header_footer_empty,
    chart,
    printed_to_pdf,
    dialog_opened,
    observation_only,
    learner_answer,
    range_selected,
    actions_done,
)


@dataclass(frozen=True)
class CheckDefinition:
    type: str
    codes: tuple[str, ...]  # theo thứ tự ưu tiên
    reads: Callable[[CheckSpec, str], list[Read]]
    evaluate: Callable[[CheckSpec, CheckContext], CheckResult]


DEFINITIONS: dict[str, CheckDefinition] = {
    m.TYPE: CheckDefinition(m.TYPE, tuple(m.CODES), m.reads, m.evaluate) for m in _MODULES
}
# Chỉ Desktop chấm được (sự kiện, xác nhận của học viên): tự kiểm trên file bỏ qua
LIVE_ONLY_TYPES = frozenset(
    {
        printed_to_pdf.TYPE,
        observation_only.TYPE,
        learner_answer.TYPE,
        range_selected.TYPE,
        dialog_opened.TYPE,
        actions_done.TYPE,
    }
)


def codes_for(check_type: str) -> tuple[str, ...]:
    """Các mã lỗi điều kiện loại này có thể trả về."""
    definition = DEFINITIONS.get(check_type)
    return definition.codes if definition else ()


@cache
def code_descriptions() -> Mapping[str, str]:
    """Mô tả tiếng Việt của từng mã lỗi (data/error_codes.json, dùng chung với Web)."""
    path = files("excel_core").joinpath("data", "error_codes.json")
    return json.loads(path.read_text(encoding="utf-8"))["codes"]


def check_reads(check: CheckSpec, default_sheet: str) -> list[Read]:
    definition = DEFINITIONS.get(check["type"])
    if definition is None:
        return []
    return definition.reads(check, check.get("sheet") or default_sheet)


def read_requests(checks: Iterable[CheckSpec], default_sheet: str) -> dict[Source, ReadRequest]:
    """Gộp nhu cầu đọc của nhiều điều kiện thành một ReadRequest cho mỗi nguồn (current/starter/solution)."""
    by_source: dict[Source, list[Read]] = {}
    for check in checks:
        for read in check_reads(check, default_sheet):
            by_source.setdefault(read.source, []).append(read)
    return {source: merge_requests(r.request for r in reads) for source, reads in by_source.items()}


def reference_requests(checks: Iterable[CheckSpec], default_sheet: str) -> dict[Source, ReadRequest]:
    """Phần cần đọc trên file đề và file đáp án: Backend gửi kèm kịch bản cho Desktop (snapshot.md mục 7)."""
    requests = read_requests(checks, default_sheet)
    return {source: request for source, request in requests.items() if source != "current"}


def run_check(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    """Chấm một điều kiện. Loại lạ, thiếu file tham chiếu, tham số sai → NOT_EVALUABLE (phiên vẫn chạy)."""
    definition = DEFINITIONS.get(check.get("type", ""))
    if definition is None:
        return CheckResult.not_evaluable(f"loại điều kiện chưa hỗ trợ: {check.get('type')!r}")
    try:
        return definition.evaluate(check, ctx)
    except (MissingReferenceError, SnapshotMissingError) as exc:
        # Bản đọc thiếu trang tính hoặc vùng (ví dụ Excel vừa đổi trang, yêu cầu đọc chưa kịp cập nhật):
        # chưa chấm được, không làm hỏng cả lượt chấm
        return CheckResult.not_evaluable(str(exc))
    except CheckSpecError as exc:
        return CheckResult.not_evaluable(f"tham số điều kiện sai: {exc}")


__all__ = [
    "DEFINITIONS",
    "LIVE_ONLY_TYPES",
    "CheckContext",
    "CheckDefinition",
    "CheckResult",
    "CheckSpec",
    "CheckSpecError",
    "CheckStatus",
    "Read",
    "Source",
    "check_reads",
    "PrintJob",
    "code_descriptions",
    "codes_for",
    "read_requests",
    "reference_requests",
    "run_check",
]
