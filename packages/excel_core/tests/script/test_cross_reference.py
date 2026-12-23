"""Tầng 2 — ràng buộc chéo mà lược đồ không diễn tả được."""

import copy
from collections.abc import Callable

import pytest

from excel_core.script import cross_reference_issues, find_schema_file, load_script, schema_issues

EXAMPLES = find_schema_file().parent / "examples"


@pytest.fixture
def b09() -> dict:
    return load_script(EXAMPLES / "b09-du-lieu-dang-so.json")


@pytest.fixture
def b22() -> dict:
    return load_script(EXAMPLES / "b22-ham-tinh-tong.json")


def broken(script: dict, change: Callable[[dict], object]) -> list[str]:
    copied = copy.deepcopy(script)
    change(copied)
    assert schema_issues(copied) == [], "ca test phải hợp lệ theo lược đồ để thấy được tầng 2"
    return [str(i) for i in cross_reference_issues(copied)]


def test_missing_reference(b09: dict):
    issues = broken(b09, lambda s: s["steps"][1].update(reference_ids=["ref_khong_co"]))
    assert issues == ["/steps/1/reference_ids/0: không có nguồn trích dẫn ref_khong_co"]


def test_hint_can_return_to_cells_after_a_verified_format(b22: dict):
    step = b22["steps"][0]
    step["hints"][3]["guide"] = [
        {"action": "select_cells", "range": "F9", "text": "Chọn vùng."},
        {"action": "click", "control": "NumberFormatNumber", "text": "Chọn Số."},
        {"action": "select_cells", "range": "F9", "text": "Nhập vào vùng được khoanh."},
    ]
    assert "/steps/0/hints/3/guide: thêm điều kiện Định dạng số để biết khi nào quay lại vùng nhập" in broken(
        b22, lambda _: None
    )
    step["checks"].append({"type": "number_format", "range": "F9", "categories": ["number"]})
    assert broken(b22, lambda _: None) == []


def test_second_selection_needs_a_red_flag_before_it(b22: dict):
    step = b22["steps"][0]
    step["guide"] = [
        {"action": "select_cells", "range": "F9", "text": "Chọn vùng."},
        {"action": "click", "control": "Bold", "text": "Bấm In đậm."},
        {"action": "select_cells", "range": "F10", "text": "Chọn vùng thứ hai."},
        {"action": "click", "control": "Italic", "text": "Bấm In nghiêng."},
    ]
    assert any(
        issue.startswith("/steps/0/guide/2: lần chọn này cần một khối Điểm kiểm tra")
        for issue in broken(b22, lambda _: None)
    )
    step["checks"].append({"id": "f9_bold", "type": "font", "range": "F9", "bold": True})
    step["checkpoints"] = [{"after": 2, "checks": ["f9_bold"], "pass_message": "F9 đã đậm."}]
    assert not any("/guide" in issue for issue in broken(b22, lambda _: None))


def test_sheet_is_opened_at_the_start_of_a_segment(b22: dict):
    step = b22["steps"][0]
    step["guide"] = [
        {"action": "select_sheet", "sheet": "Bài 01", "text": "Mở trang tính Bài 01."},
        {"action": "select_cells", "range": "F9", "text": "Chọn F9."},
        {"action": "click", "control": "AutoSum", "text": "Bấm AutoSum."},
    ]
    assert not any("/guide" in issue for issue in broken(b22, lambda _: None))
    step["guide"].insert(2, {"action": "select_sheet", "sheet": "Bài 01", "text": "Mở lại."})
    assert any(
        issue.startswith("/steps/0/guide/2: chọn trang tính phải đứng đầu chuỗi")
        for issue in broken(b22, lambda _: None)
    )


def test_added_sheet_needs_a_sheet_exists_check(b22: dict):
    # Thêm trang tính (bấm + rồi đổi tên tab): thiếu điều kiện Trang tính tồn tại thì không bao giờ qua bước
    step = b22["steps"][0]
    step["guide"] = [{"action": "add_sheet", "sheet": "Tổng hợp", "text": "Thêm trang Tổng hợp."}]
    assert (
        "/steps/0/guide/0: thêm trang tính Tổng hợp cần điều kiện Trang tính tồn tại cho trang đó"
        in broken(b22, lambda _: None)
    )
    # Mẫu tên không phân biệt hoa thường
    step["checks"].append({"type": "sheet_exists", "name_pattern": r"tổng\ hợp"})
    assert not any("/guide" in issue for issue in broken(b22, lambda _: None))


def test_duplicate_step_id(b22: dict):
    issues = broken(b22, lambda s: s["steps"][1].update(id=s["steps"][0]["id"]))
    assert "/steps: trùng id bước s1_first_total" in issues


def test_sheet_groups_use_step_order_and_primary_sheet(b22: dict):
    first, second, third = b22["steps"]
    cells = third["targets"]["cells"]
    for cell in cells:
        cell["sheet"] = "Bài 02"
    for item in third["hints"][2]["highlight"]:
        if "cells" in item:
            item["cells"]["sheet"] = "Bài 02"
    b22["sheet_groups"] = [
        {"sheet": b22["exercise"]["sheet"], "step_ids": [first["id"], second["id"]]},
        {"sheet": "Bài 02", "step_ids": [third["id"]]},
    ]
    assert broken(b22, lambda _: None) == []

    def come_back(script: dict) -> None:
        """Làm dở một trang, sang trang khác rồi quay lại."""
        script["steps"].insert(1, script["steps"].pop())
        groups = script["sheet_groups"]
        script["sheet_groups"] = [{**groups[0], "step_ids": [first["id"]]}, groups[1]]
        script["sheet_groups"].append({**groups[0], "step_ids": [second["id"]]})

    assert broken(b22, come_back) == []
    assert broken(b22, lambda s: s["sheet_groups"][0]["step_ids"].reverse()) == [
        "/sheet_groups: mỗi bước phải thuộc đúng một nhóm và giữ thứ tự trong steps"
    ]
    assert broken(b22, lambda s: s["sheet_groups"][1].update(sheet="Bài 03")) == [
        "/steps/2/targets/cells: trang tính chính Bài 02 khác nhóm Bài 03"
    ]


def test_notice_anchor_must_stay_on_step_sheet(b22: dict):
    def place(script: dict, sheet: str | None) -> None:
        anchor = {"range": "F9", **({"sheet": sheet} if sheet else {})}
        step = script["steps"][0]
        step["task_anchor"] = anchor
        step["notices"] = [
            {"text": "Lưu ý: không sửa cột Đơn giá."},
            {"text": "Kết quả ở đây.", "anchor": anchor},
        ]

    assert broken(b22, lambda s: place(s, None)) == []
    assert broken(b22, lambda s: place(s, "Trang khác")) == [
        "/steps/0/task_anchor: thông báo đặt ở trang tính Trang khác, không thuộc vùng của bước",
        "/steps/0/notices/1/anchor: thông báo đặt ở trang tính Trang khác, không thuộc vùng của bước",
    ]


def test_checkpoints_point_to_verifiable_checks_in_flow_order(b22: dict):
    def gate(script: dict, flags: list[tuple[int, list[str]]]) -> None:
        step = script["steps"][0]
        step["checks"][0]["id"] = "s1_tong"
        step["checks"].append({"type": "observation_only", "id": "s1_xem", "confirm_text": "Đã xem kết quả?"})
        step["guide"] = [
            {"action": "select_cells", "range": "F9", "text": "Chọn ô Tổng tiền."},
            {"action": "click", "control": "AutoSum", "tab": "TabHome", "text": "Bấm Tính tổng."},
        ]
        step["checkpoints"] = [
            {"after": after, "checks": ids, "pass_message": "Đúng rồi."} for after, ids in flags
        ]

    total = 2
    assert broken(b22, lambda s: gate(s, [(0, ["s1_tong"]), (total, ["s1_tong"])])) == []
    assert broken(b22, lambda s: gate(s, [(total, ["s1_tong"]), (0, ["khong_co", "s1_xem"])])) == [
        "/steps/0/checkpoints/1/after: các cờ phải theo thứ tự trong luồng (after tăng dần)",
        "/steps/0/checkpoints/1/checks/0: không có điều kiện khong_co trong checks của bước",
        "/steps/0/checkpoints/1/checks/1: điểm kiểm tra không dựa vào observation_only"
        " vì không kiểm chứng được",
    ]
    assert broken(b22, lambda s: gate(s, [(total + 1, ["s1_tong"])])) == [
        f"/steps/0/checkpoints/0/after: cờ đặt sau thao tác {total + 1} nhưng guide chỉ có {total} thao tác"
    ]


def test_completion_points_to_missing_step(b22: dict):
    issues = broken(b22, lambda s: s["completion"]["criteria"][0]["step_ids"].append("s9_khong_co"))
    assert issues == ["/completion/criteria/0/step_ids/2: trỏ tới bước không có: s9_khong_co"]


def test_feedback_code_must_be_returnable(b22: dict):
    # s1 không có điều kiện nào trả "missing_sheet"
    issues = broken(
        b22, lambda s: s["steps"][0]["feedback"].append({"code": "missing_sheet", "message": "x"})
    )
    assert issues == ["/steps/0/feedback/3/code: không điều kiện nào của bước trả mã missing_sheet"]


def test_feedback_code_from_global_check_is_allowed(b09: dict):
    feedback = {"code": "source_modified", "message": "Bạn vừa sửa bảng số liệu thô."}
    assert broken(b09, lambda s: s["steps"][0]["feedback"].append(feedback)) == []


def test_immediate_code_must_be_returnable(b09: dict):
    issues = broken(b09, lambda s: s["steps"][3]["signals"]["immediate_codes"].append("missing_chart"))
    assert issues == ["/steps/3/signals/immediate_codes: không điều kiện nào của bước trả mã missing_chart"]


def test_duplicate_feedback_code(b22: dict):
    duplicate = {"code": "wrong_value", "message": "Lặp lại"}
    assert "/steps/2/feedback: mã wrong_value có hơn một phản hồi" in broken(
        b22, lambda s: s["steps"][2]["feedback"].append(duplicate)
    )


def test_highlight_must_stay_inside_targets(b09: dict):
    def move_highlight(s: dict) -> None:
        s["steps"][1]["hints"][2]["highlight"][0]["cells"]["range"] = "F10:F20"

    assert broken(b09, move_highlight) == [
        "/steps/1/hints/2/highlight/0: vùng F10:F20 không nằm trong targets.cells của bước"
    ]


def test_highlight_button_must_be_a_target(b09: dict):
    def other_button(s: dict) -> None:
        s["steps"][1]["hints"][2]["highlight"][1]["ui"]["control"] = "AlignRight"

    assert broken(b09, other_button) == [
        "/steps/1/hints/2/highlight/1: nút AlignRight không có trong targets.ui của bước"
    ]


def test_expected_range_must_have_same_size(b09: dict):
    def shrink(s: dict) -> None:
        s["steps"][0]["checks"][0]["expected"]["range"] = "F18:F21"

    assert broken(b09, shrink) == [
        "/steps/0/checks/0/expected: vùng F18:F21 khác kích thước vùng kiểm F10:F14"
    ]


def test_duplicate_check_id(b09: dict):
    issues = broken(b09, lambda s: s["steps"][0]["checks"][0].update(id="raw_table_kept"))
    assert issues == ["/: trùng id điều kiện raw_table_kept"]


CONFORMANCE = find_schema_file().parent / "conformance" / "cross-reference.json"


def _apply(script: dict, pointer: str, value: object) -> None:
    *parents, last = pointer.lstrip("/").split("/")
    node: object = script
    for part in parents:
        node = node[int(part)] if isinstance(node, list) else node[part]  # type: ignore[index]
    if isinstance(node, list):
        if last == "-":
            node.append(copy.deepcopy(value))
        else:
            node[int(last)] = copy.deepcopy(value)
    else:
        node[last] = copy.deepcopy(value)  # type: ignore[index]


def _conformance_cases() -> list[dict]:
    import json

    return json.loads(CONFORMANCE.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", _conformance_cases(), ids=lambda case: case["name"])
def test_shared_conformance_cases(b22: dict, case: dict):
    """Cùng bộ ca với trình soạn Web (editorLogic.test.ts): hai bên phải cùng phát hiện mỗi lỗi."""
    script = copy.deepcopy(b22)
    for pointer, value in case["set"]:
        _apply(script, pointer, value)
    assert schema_issues(script) == [], "ca kiểm phải hợp lệ theo lược đồ"
    paths = [issue.path for issue in cross_reference_issues(script)]
    if not case["expect"]:
        assert paths == []
    for expected in case["expect"]:
        assert any(p == expected or (expected != "/" and p.startswith(f"{expected}/")) for p in paths), paths


@pytest.fixture
def dialog_example() -> dict:
    return load_script(EXAMPLES / "b09-dinh-dang-hop-thoai.json")


def test_dialog_example_has_no_cross_reference_issue(dialog_example: dict):
    assert [str(i) for i in cross_reference_issues(dialog_example)] == []


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"dialog": "Khong"}, "/steps/0/guide/2/dialog: hộp thoại Khong chưa có trong danh mục"),
        (
            {"control": "khong_co"},
            "/steps/0/guide/2/control: hộp thoại FormatCells không có điều khiển khong_co",
        ),
        ({"tab": "khong_co"}, "/steps/0/guide/2/tab: hộp thoại FormatCells không có tab khong_co"),
        (
            {"tab": "border"},
            "/steps/0/guide/2/tab: điều khiển category_currency nằm ở tab number, không phải border",
        ),
    ],
)
def test_dialog_guide_must_match_the_catalog(dialog_example: dict, change: dict, expected: str):
    issues = broken(dialog_example, lambda s: s["steps"][0]["guide"][2].update(change))
    assert issues == [expected]


def test_dialog_guide_needs_a_tab_or_a_control(dialog_example: dict):
    issues = broken(dialog_example, lambda s: s["steps"][0]["guide"][2].pop("control"))
    assert issues == ["/steps/0/guide/2: thao tác trong hộp thoại cần tab hoặc điều khiển"]
