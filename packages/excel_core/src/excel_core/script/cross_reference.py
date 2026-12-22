"""Tầng 2: ràng buộc mà lược đồ JSON không diễn tả được (luoc-do-kich-ban.md mục 3).

Chạy được khi không có file Excel: Backend trước khi lưu, Desktop sau khi tải.
"""

import contextlib
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from typing import Any

from excel_core.address import AddressError, parse_range
from excel_core.checks import codes_for
from excel_core.dialog_catalog import dialog_catalog
from excel_core.script.schema import ScriptIssue

type Script = Mapping[str, Any]


def _duplicates(values: list[str]) -> set[str]:
    return {value for value, count in Counter(values).items() if count > 1}


def _check_issues(path: str, check: Mapping[str, Any]) -> Iterator[ScriptIssue]:
    expected = check.get("expected", {})
    if expected.get("from") == "range" and "range" in check:
        source, target = parse_range(expected["range"]), parse_range(check["range"])
        if (source.width, source.height) != (target.width, target.height):
            yield ScriptIssue(f"{path}/expected", f"vùng {source} khác kích thước vùng kiểm {target}")
    if check.get("type") == "visible_rows" and expected.get("from") != "solution":
        yield ScriptIssue(f"{path}/expected", "visible_rows chỉ nhận expected: {from: solution}")


def _target_issues(path: str, step: Mapping[str, Any], default_sheet: str) -> Iterator[ScriptIssue]:
    """Vùng/nút được khoanh ở gợi ý cấp 3 phải nằm trong targets của bước."""
    targets = [
        (cell.get("sheet") or default_sheet, parse_range(cell["range"])) for cell in step["targets"]["cells"]
    ]
    controls = {ui["control"] for ui in step["targets"].get("ui", [])}
    for index, hint in enumerate(step["hints"]):
        if hint.get("highlight") == [] and (targets or controls):
            yield ScriptIssue(f"{path}/hints/{index}/highlight", "chưa chọn vị trí cần khoanh")
        for h, item in enumerate(hint.get("highlight", [])):
            where = f"{path}/hints/{index}/highlight/{h}"
            if "cells" in item:
                sheet = item["cells"].get("sheet") or default_sheet
                rng = parse_range(item["cells"]["range"])
                if not any(s == sheet and t.contains(rng) for s, t in targets):
                    yield ScriptIssue(where, f"vùng {rng} không nằm trong targets.cells của bước")
            if "ui" in item and item["ui"]["control"] not in controls:
                yield ScriptIssue(where, f"nút {item['ui']['control']} không có trong targets.ui của bước")


# Kết quả chỉ có được bằng lệnh trên Ribbon (không gõ vào ô được): cờ kiểm chúng mà đứng ngay sau chọn vùng
# thì luồng thiếu khối Chức năng, gia sư dẫn tới chọn vùng rồi không còn gì để dẫn
COMMAND_ONLY_CHECKS = frozenset({"merged", "alignment", "border", "fill"})
FLAG_AFTER_SELECTION_MESSAGE = (
    "cờ kiểm gộp ô / căn lề / kẻ khung / tô nền nhưng đặt ngay sau thao tác chọn vùng: gia sư dẫn tới chọn "
    "vùng rồi không còn gì để dẫn; thêm khối Chức năng (ví dụ Trộn) trước cờ"
)


def _checkpoint_issues(path: str, step: Mapping[str, Any]) -> Iterator[ScriptIssue]:
    """Red Flag chỉ dựa trên điều kiện chấm được của chính bước, đặt đúng chỗ trong chuỗi guide."""
    by_id = {check["id"]: check for check in step["checks"] if "id" in check}
    guide = step.get("guide", [])
    total = len(guide)
    previous = -1
    for c, checkpoint in enumerate(step.get("checkpoints", [])):
        base = f"{path}/checkpoints/{c}"
        after = checkpoint["after"]
        if after > total:
            yield ScriptIssue(
                f"{base}/after", f"cờ đặt sau thao tác {after} nhưng guide chỉ có {total} thao tác"
            )
        if after < previous:
            yield ScriptIssue(f"{base}/after", "các cờ phải theo thứ tự trong luồng (after tăng dần)")
        previous = after
        if 0 < after <= total and guide[after - 1]["action"] in {"select", "select_cells"}:
            types = {by_id[check_id]["type"] for check_id in checkpoint["checks"] if check_id in by_id}
            if types & COMMAND_ONLY_CHECKS and "range_selected" not in types:
                yield ScriptIssue(base, FLAG_AFTER_SELECTION_MESSAGE)
        for i, check_id in enumerate(checkpoint["checks"]):
            where = f"{base}/checks/{i}"
            check = by_id.get(check_id)
            if check is None:
                yield ScriptIssue(where, f"không có điều kiện {check_id} trong checks của bước")
            elif check["type"] == "observation_only":
                yield ScriptIssue(
                    where, "điểm kiểm tra không dựa vào observation_only vì không kiểm chứng được"
                )


def _notice_issues(path: str, step: Mapping[str, Any], default_sheet: str) -> Iterator[ScriptIssue]:
    """Thông báo chỉ đặt được trên trang tính của bước: trang khác thì học viên không thấy."""
    cells = step["targets"]["cells"] or [step["targets"]]  # không có vùng ô: trang tính của bước
    sheets = {cell.get("sheet") or default_sheet for cell in cells}
    anchors = [(f"{path}/task_anchor", step.get("task_anchor"))]
    anchors += [
        (f"{path}/notices/{i}/anchor", n.get("anchor")) for i, n in enumerate(step.get("notices", []))
    ]
    for where, anchor in anchors:
        if anchor is None:
            continue
        sheet = anchor.get("sheet") or default_sheet
        if sheet not in sheets:
            yield ScriptIssue(where, f"thông báo đặt ở trang tính {sheet}, không thuộc vùng của bước")


def _catalog_issues(path: str, step: Mapping[str, Any]) -> Iterator[ScriptIssue]:
    """Điều kiện in và hộp thoại: khoảng trang không ngược, hộp thoại có trong danh mục."""
    for i, check in enumerate(step["checks"]):
        if check["type"] == "dialog_opened" and check["dialog"] not in dialog_catalog():
            yield ScriptIssue(
                f"{path}/checks/{i}/dialog", f"không có hộp thoại {check['dialog']} trong danh mục"
            )
        if check["type"] == "printed_to_pdf" and check.get("from_page", 1) > check.get("to_page", 1000):
            yield ScriptIssue(f"{path}/checks/{i}/to_page", "trang cuối phải từ trang đầu trở đi")


def _code_issues(path: str, step: Mapping[str, Any], global_codes: set[str]) -> Iterator[ScriptIssue]:
    """Mã lỗi trong feedback và immediate_codes phải là mã mà điều kiện thật sự trả về được."""
    codes = set(global_codes)
    for check in step["checks"]:
        codes.update(codes_for(check["type"]))
    feedback_codes = [f["code"] for f in step.get("feedback", [])]
    for code in sorted(_duplicates(feedback_codes)):
        yield ScriptIssue(f"{path}/feedback", f"mã {code} có hơn một phản hồi")
    for i, code in enumerate(feedback_codes):
        if code not in codes:
            yield ScriptIssue(f"{path}/feedback/{i}/code", f"không điều kiện nào của bước trả mã {code}")
    for code in step.get("signals", {}).get("immediate_codes", []):
        if code not in codes:
            yield ScriptIssue(
                f"{path}/signals/immediate_codes", f"không điều kiện nào của bước trả mã {code}"
            )


def _reference_issues(path: str, step: Mapping[str, Any], reference_ids: set[str]) -> Iterator[ScriptIssue]:
    # Lỗi trỏ đúng chỗ dùng nguồn (bước hoặc cấp gợi ý) để trình soạn mở đúng ô chọn nguồn
    used = [(f"{path}/reference_ids/{i}", ref) for i, ref in enumerate(step.get("reference_ids", []))]
    for h, hint in enumerate(step["hints"]):
        used += [
            (f"{path}/hints/{h}/reference_ids/{i}", ref)
            for i, ref in enumerate(hint.get("reference_ids", []))
        ]
    for where, ref in used:
        if ref not in reference_ids:
            yield ScriptIssue(where, f"không có nguồn trích dẫn {ref}")


GUIDE_SELECTION_MESSAGE = (
    "lần chọn này cần một khối Điểm kiểm tra ngay trước nó, hoặc xóa khối Chọn vùng đứng trước "
    "(gia sư chỉ dẫn vùng mới khi đã kiểm xong các thao tác trước)"
)
GUIDE_SHEET_MESSAGE = (
    "chọn trang tính phải đứng đầu chuỗi hoặc ngay sau một khối Điểm kiểm tra "
    "(gia sư mở trang tính trước rồi mới dẫn các thao tác trên trang đó)"
)
SELECTIONS = {"select", "select_cells", "select_sheet"}


def _dialog_issues(path: str, item: Mapping[str, Any]) -> Iterator[ScriptIssue]:
    """Thao tác trong hộp thoại phải chỉ tới hộp thoại, tab, điều khiển có trong danh mục dialogs.json."""
    info = dialog_catalog().get(item["dialog"])
    if info is None:
        yield ScriptIssue(f"{path}/dialog", f"hộp thoại {item['dialog']} chưa có trong danh mục")
        return
    tab = item.get("tab")
    if not tab and not item.get("control"):
        yield ScriptIssue(path, "thao tác trong hộp thoại cần tab hoặc điều khiển")
    if tab and info.tab(tab) is None:
        yield ScriptIssue(f"{path}/tab", f"hộp thoại {info.id} không có tab {tab}")
    control = info.control(item["control"]) if item.get("control") else None
    if item.get("control") and control is None:
        yield ScriptIssue(f"{path}/control", f"hộp thoại {info.id} không có điều khiển {item['control']}")
    elif control is not None and tab and info.tab(tab) is not None and control.tab not in (None, tab):
        yield ScriptIssue(f"{path}/tab", f"điều khiển {control.id} nằm ở tab {control.tab}, không phải {tab}")


def _guide_issues(
    path: str, owner: Mapping[str, Any], types: list[str], starts: frozenset[int] = frozenset()
) -> Iterator[ScriptIssue]:
    """Desktop dẫn mỗi đoạn của chuỗi (đoạn mở đầu bởi một Red Flag) từ thao tác chọn vùng ở đầu đoạn.

    Chọn vùng ở giữa đoạn chỉ hợp lệ khi là thao tác cuối "quay lại vùng nhập" sau khi định dạng số đạt.
    """
    actions = [item["action"] for item in owner.get("guide", [])]
    last = len(actions) - 1
    for i, item in enumerate(owner.get("guide", [])):
        if item["action"] == "dialog":
            yield from _dialog_issues(f"{path}/{i}", item)
    for i, action in enumerate(actions):
        if i == 0 or i in starts or action not in SELECTIONS:
            continue
        segment = max([0, *(start for start in starts if start < i)])
        if all(previous == "select_sheet" for previous in actions[segment:i]):
            continue  # mở trang tính rồi chọn vùng trên trang đó
        if action == "select_sheet":
            yield ScriptIssue(f"{path}/{i}", GUIDE_SHEET_MESSAGE)
            continue
        opened = {"click", "dialog"} & set(actions[segment:i])
        returns = i == last and action == "select_cells" and bool(opened)
        if not returns:
            yield ScriptIssue(f"{path}/{i}", GUIDE_SELECTION_MESSAGE)
        elif "number_format" not in types:
            yield ScriptIssue(path, "thêm điều kiện Định dạng số để biết khi nào quay lại vùng nhập")
        elif all(kind == "number_format" for kind in types):
            yield ScriptIssue(path, "thêm điều kiện nhập dữ liệu hoặc xác nhận để hoàn tất bước")


def _step_issues(script: Script) -> Iterator[ScriptIssue]:
    default_sheet = script["exercise"]["sheet"]
    reference_ids = {r["id"] for r in script.get("references", [])}
    global_codes = {code for check in script.get("global_checks", []) for code in codes_for(check["type"])}
    for s, step in enumerate(script["steps"]):
        path = f"/steps/{s}"
        types = [check["type"] for check in step["checks"]]
        if types.count("learner_answer") > 1 or "learner_answer" in types and "observation_only" in types:
            yield ScriptIssue(
                f"{path}/checks", "bước có câu hỏi chỉ nhận một câu trả lời và không dùng Đã xong"
            )
        starts = frozenset(checkpoint["after"] for checkpoint in step.get("checkpoints", []))
        yield from _guide_issues(f"{path}/guide", step, types, starts)
        yield from _added_sheet_issues(path, step)
        for i, hint in enumerate(step["hints"], start=1):
            if hint.get("level") != i:
                yield ScriptIssue(f"{path}/hints/{i - 1}", f"gợi ý thứ {i} có cấp {hint.get('level')}")
            yield from _guide_issues(f"{path}/hints/{i - 1}/guide", hint, types)
        for c, check in enumerate(step["checks"]):
            yield from _check_issues(f"{path}/checks/{c}", check)
        yield from _target_issues(path, step, default_sheet)
        yield from _notice_issues(path, step, default_sheet)
        yield from _checkpoint_issues(path, step)
        yield from _catalog_issues(path, step)
        yield from _code_issues(path, step, global_codes)
        yield from _reference_issues(path, step, reference_ids)


def _added_sheet_issues(path: str, step: Mapping[str, Any]) -> Iterator[ScriptIssue]:
    """Thêm trang tính (add_sheet) cần điều kiện Trang tính tồn tại cho đúng trang đó: không có thì gia sư dẫn
    học viên thêm trang nhưng không bao giờ xác nhận được bước."""
    patterns = [check["name_pattern"] for check in step["checks"] if check["type"] == "sheet_exists"]

    def checked(sheet: str) -> bool:
        with contextlib.suppress(re.error):
            return any(re.fullmatch(pattern, sheet, re.IGNORECASE) for pattern in patterns)
        return False

    for i, item in enumerate(step.get("guide", [])):
        if item["action"] == "add_sheet" and not checked(item["sheet"]):
            yield ScriptIssue(
                f"{path}/guide/{i}",
                f"thêm trang tính {item['sheet']} cần điều kiện Trang tính tồn tại cho trang đó",
            )


def _sheet_group_issues(script: Script, step_ids: list[str]) -> Iterator[ScriptIssue]:
    groups = script.get("sheet_groups")
    if groups is None:
        return
    sheets = [group["sheet"] for group in groups for _ in group["step_ids"]]
    for sheet in sorted(_duplicates([group["sheet"] for group in groups])):
        yield ScriptIssue("/sheet_groups", f"trang tính {sheet} xuất hiện ở nhiều nhóm")
    if [step_id for group in groups for step_id in group["step_ids"]] != step_ids:
        yield ScriptIssue("/sheet_groups", "mỗi bước phải thuộc đúng một nhóm và giữ thứ tự trong steps")
        return
    for index, (step, sheet) in enumerate(zip(script["steps"], sheets, strict=True)):
        cells = step["targets"]["cells"]
        primary = next((cell for cell in cells if cell["role"] == "target"), cells[0] if cells else {})
        actual = primary.get("sheet") or step["targets"].get("sheet") or script["exercise"]["sheet"]
        if actual != sheet:
            yield ScriptIssue(f"/steps/{index}/targets/cells", f"trang tính chính {actual} khác nhóm {sheet}")


def cross_reference_issues(script: Script) -> list[ScriptIssue]:
    """Tầng 2. Gọi sau khi kịch bản đã qua tầng 1 (lược đồ)."""
    issues: list[ScriptIssue] = []
    step_ids = [s["id"] for s in script["steps"]]
    for step_id in sorted(_duplicates(step_ids)):
        issues.append(ScriptIssue("/steps", f"trùng id bước {step_id}"))
    issues.extend(_sheet_group_issues(script, step_ids))
    all_checks = [*script.get("global_checks", []), *(c for s in script["steps"] for c in s["checks"])]
    for check_id in sorted(_duplicates([c["id"] for c in all_checks if "id" in c])):
        issues.append(ScriptIssue("/", f"trùng id điều kiện {check_id}"))
    for g, check in enumerate(script.get("global_checks", [])):
        issues.extend(_check_issues(f"/global_checks/{g}", check))
    try:
        issues.extend(_step_issues(script))
    except AddressError as exc:
        issues.append(ScriptIssue("/steps", f"địa chỉ không hợp lệ: {exc}"))
    for c, criterion in enumerate(script.get("completion", {}).get("criteria", [])):
        for s, step_id in enumerate(criterion["step_ids"]):
            if step_id not in step_ids:
                path = f"/completion/criteria/{c}/step_ids/{s}"
                issues.append(ScriptIssue(path, f"trỏ tới bước không có: {step_id}"))
    return issues
