"""Điều kiện chọn vùng chỉ đạt bằng tín hiệu đúng trang tính và đúng toàn bộ vùng."""

import pytest

from excel_core.checks import LIVE_ONLY_TYPES, CheckStatus, read_requests
from excel_core.script.schema import valid_step_check

CHECK = {"type": "range_selected", "range": "E7:E10"}


@pytest.mark.parametrize(
    ("selections", "passed"),
    [
        (frozenset(), False),
        (frozenset({("S", "$E$7:$E$10")}), True),
        (frozenset({("S", "E7:E9")}), False),
        (frozenset({("S", "E7:E11")}), False),
        (frozenset({("Khác", "E7:E10")}), False),
        (frozenset({("S", "E7:E8,E9:E10")}), False),
    ],
)
def test_selection_requires_exact_sheet_and_range(kit, selections, passed):
    result = kit.run(CHECK, kit.book(), selected_ranges=selections)
    assert result.passed is passed
    assert result.code == (None if passed else "range_not_selected")


def test_selection_uses_explicit_sheet_and_does_not_require_snapshot_cells(kit):
    check = {**CHECK, "sheet": "Thực hành"}
    result = kit.run(check, kit.book(), selected_ranges=frozenset({("Thực hành", "E7:E10")}))
    assert result.passed


def test_file_only_cannot_prove_selection_and_schema_requires_range(kit):
    assert kit.run(CHECK, kit.book()).status == CheckStatus.NOT_EVALUABLE
    assert CHECK["type"] in LIVE_ONLY_TYPES
    assert read_requests([CHECK], "S") == {}
    assert valid_step_check(CHECK)
    assert not valid_step_check({"type": "range_selected"})
    assert not valid_step_check({**CHECK, "range": "E7:E8,E9:E10"})
