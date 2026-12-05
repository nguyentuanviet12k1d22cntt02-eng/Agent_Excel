"""Chuyển ngược kịch bản v1 → tài liệu soạn authoring/1 (soan-thu-cong.md mục 4).

Dùng khi mở phiên bản cũ chưa có tài liệu soạn và khi nhập JSON. Yêu cầu: biên dịch lại ra đúng kịch bản cũ
(`compile_authoring(decompile_script(s)) == s`, bỏ qua danh sách rỗng tùy chọn). Chọn cột/dòng thành khối
`lines`, quan sát nút thành khối Ribbon có `observe`, thao tác cấu trúc thành khối `operation`; phần chưa
có khối tương ứng giữ nguyên văn trong khối `raw`.

Bố cục khối của một bước: Yêu cầu bước, thông báo, rồi luồng thao tác theo `guide` (Red Flag xen đúng vị trí
`after`, chỉ trỏ điều kiện qua `uses`), rồi vùng và nút không vào luồng, rồi các khối giữ điều kiện theo đúng
thứ tự `checks` — nhờ vậy thứ tự điều kiện và vùng mục tiêu được giữ nguyên khi biên dịch lại.
"""

from collections.abc import Iterator, Mapping
from typing import Any

from excel_core.authoring.compile import call_text
from excel_core.authoring.schema import FORMAT
from excel_core.formula import FormulaError, function_calls
from excel_core.script.self_check import step_sheet

type Json = dict[str, Any]


def decompile_script(script: Mapping[str, Any]) -> Json:
    """Kịch bản v1 hợp lệ (đã qua tầng 1) → tài liệu soạn."""
    ids = _BlockIds()
    exercise = script["exercise"]
    doc: Json = {
        "format": FORMAT,
        "exercise": {
            "title": exercise["title"],
            **({"summary": exercise["summary"]} if "summary" in exercise else {}),
            "sheet": exercise["sheet"],
            **({"skills": list(exercise["skills"])} if "skills" in exercise else {}),
        },
    }
    for key in ("meta", "references", "global_checks", "completion"):
        if key in script:
            doc[key] = script[key]
    steps = {step["id"]: step for step in script["steps"]}
    if "sheet_groups" in script:
        runs = [(group["sheet"], [steps[i] for i in group["step_ids"]]) for group in script["sheet_groups"]]
    else:
        doc["emit_sheet_groups"] = False
        runs = list(_runs_by_sheet(script["steps"], exercise["sheet"]))
    doc["groups"] = [
        {"id": f"g{n}", "sheet": sheet, "steps": [_step(step, ids) for step in members]}
        for n, (sheet, members) in enumerate(runs, start=1)
    ]
    return doc


class _BlockIds:
    def __init__(self) -> None:
        self.count = 0

    def __call__(self) -> str:
        self.count += 1
        return f"b{self.count:06d}"


def _runs_by_sheet(steps: list[Json], default_sheet: str) -> Iterator[tuple[str, list[Json]]]:
    """Kịch bản cũ chưa có sheet_groups: gom các bước liền nhau cùng trang tính chính."""
    current: tuple[str, list[Json]] | None = None
    for step in steps:
        sheet = step_sheet(step, default_sheet)
        if current is None or current[0] != sheet:
            if current is not None:
                yield current
            current = (sheet, [])
        current[1].append(step)
    if current is not None:
        yield current


def _anchor(anchor: Mapping[str, Any]) -> Json:
    return {**({"sheet": anchor["sheet"]} if "sheet" in anchor else {}), "range": anchor["range"]}


def _range_block(
    block_id: str, cell: Mapping[str, Any] | None, *, in_guide: bool, text: str | None = None
) -> Json:
    block: Json = {"id": block_id, "kind": "range"}
    if cell is None:
        return block
    if "sheet" in cell:
        block["sheet"] = cell["sheet"]
    block["range"] = cell["range"]
    block["role"] = cell["role"]
    if "label" in cell:
        block["label"] = cell["label"]
    if text is not None:
        block["instruction"] = text
    block["in_guide"] = in_guide
    return block


def _ribbon_block(
    block_id: str,
    target: Mapping[str, Any],
    *,
    in_guide: bool,
    text: str | None = None,
    observe: bool = False,
) -> Json:
    block: Json = {"id": block_id, "kind": "ribbon", "control": target["control"]}
    for key in ("tab", "label"):
        if key in target:
            block[key] = target[key]
    if text is not None:
        block["instruction"] = text
    block["in_guide"] = in_guide
    if observe:
        block["observe"] = True
    return block


def _step(step: Mapping[str, Any], ids: _BlockIds) -> Json:
    blocks: list[Json] = []
    task: Json = {"id": ids(), "kind": "task", "text": step["task"]}
    if "task_anchor" in step:
        task["anchor"] = _anchor(step["task_anchor"])
    blocks.append(task)
    for notice in step.get("notices", []):
        blocks.append(
            {
                "id": ids(),
                "kind": "notice",
                "text": notice["text"],
                **({"anchor": _anchor(notice["anchor"])} if "anchor" in notice else {}),
            }
        )
    blocks += _flow(step, ids)
    if "operation" in step:
        operation = step["operation"]
        block = {"id": ids(), "kind": "operation", **{k: operation[k] for k in ("action", "axis", "lines")}}
        for key in ("count", "sizes"):
            if key in operation:
                block[key] = operation[key]
        blocks.append(block)
    blocks += _check_blocks(step["checks"], ids)

    out: Json = {"id": step["id"], "title": step["title"]}
    for key in ("skills", "reference_ids"):
        if key in step:
            out[key] = list(step[key])
    out["blocks"] = blocks
    out["hints"] = {str(hint["level"]): _hint(hint) for hint in step["hints"]}
    if "feedback" in step:
        out["feedback"] = [dict(item) for item in step["feedback"]]
    if "signals" in step:
        out["signals"] = step["signals"]
    return out


def _flow(step: Mapping[str, Any], ids: _BlockIds) -> list[Json]:
    """Ghép `guide` với `targets` (giữ thứ tự cả hai) và xen Red Flag theo `after`."""
    guide = step.get("guide", [])
    cells = step["targets"]["cells"]
    ui = step["targets"].get("ui", [])
    gates = list(step.get("checkpoints", []))
    blocks: list[Json] = []
    ci = ui_index = 0

    def flags(position: int) -> None:
        while gates and gates[0]["after"] <= position:
            gate = gates.pop(0)
            block: Json = {"id": ids(), "kind": "checkpoint", "uses": list(gate["checks"])}
            block["pass_message"] = gate["pass_message"]
            if "fail_message" in gate:
                block["fail_message"] = gate["fail_message"]
            blocks.append(block)

    for position, item in enumerate(guide):
        flags(position)
        action = item["action"]
        if action == "select_cells":
            match = next((j for j in range(ci, len(cells)) if cells[j]["range"] == item["range"]), None)
            if match is None:
                block = {"id": ids(), "kind": "range", "range": item["range"], "role": "target"}
                blocks.append({**block, "instruction": item["text"], "in_targets": False, "in_guide": True})
                continue
            blocks += [_range_block(ids(), cell, in_guide=False) for cell in cells[ci:match]]
            blocks.append(_range_block(ids(), cells[match], in_guide=True, text=item["text"]))
            ci = match + 1
        elif action in ("enter_formula", "fill"):
            block = _formula_block(ids(), item) if action == "enter_formula" else _fill_block(ids(), item)
            match = next(
                (
                    j
                    for j in range(ci, len(cells))
                    if cells[j]["range"] == item["range"] and cells[j]["role"] == "target"
                ),
                None,
            )
            if match is None:
                block["in_targets"] = False
            else:
                blocks += [_range_block(ids(), cell, in_guide=False) for cell in cells[ci:match]]
                for key in ("sheet", "label"):
                    if key in cells[match]:
                        block[key] = cells[match][key]
                ci = match + 1
            blocks.append(block)
        elif action == "select":
            blocks.append(
                {
                    "id": ids(),
                    "kind": "lines",
                    "axis": item["axis"],
                    "lines": list(item["lines"]),
                    "instruction": item["text"],
                }
            )
        elif action in ("click", "observe"):
            observe = action == "observe"
            match = next(
                (
                    j
                    for j in range(ui_index, len(ui))
                    if ui[j]["control"] == item["control"] and ui[j].get("tab") == item.get("tab")
                ),
                None,
            )
            if match is None:
                target = {key: item[key] for key in ("control", "tab") if key in item}
                block = _ribbon_block(ids(), target, in_guide=True, text=item["text"], observe=observe)
                blocks.append({**block, "in_targets": False})
                continue
            blocks += [_ribbon_block(ids(), target, in_guide=False) for target in ui[ui_index:match]]
            blocks.append(_ribbon_block(ids(), ui[match], in_guide=True, text=item["text"], observe=observe))
            ui_index = match + 1
        elif action in {"select_sheet", "add_sheet"}:
            block = {"id": ids(), "kind": "sheet", "sheet": item["sheet"]}
            if action == "add_sheet":
                block["add"] = True
            blocks.append({**block, "instruction": item["text"]})
        elif action == "dialog":
            block = {"id": ids(), "kind": "dialog", "dialog": item["dialog"]}
            block |= {key: item[key] for key in ("tab", "control") if key in item}
            blocks.append({**block, "instruction": item["text"]})
        elif blocks and blocks[-1]["kind"] == "raw" and set(blocks[-1]) == {"id", "kind", "guide_items"}:
            blocks[-1]["guide_items"].append(item)  # gộp các thao tác chưa có khối liền nhau
        else:
            blocks.append({"id": ids(), "kind": "raw", "guide_items": [item]})
    flags(len(guide))
    flags(10**6)  # cờ có after vượt quá số thao tác (kịch bản cũ): đặt ở cuối luồng
    blocks += [_range_block(ids(), cell, in_guide=False) for cell in cells[ci:]]
    blocks += [_ribbon_block(ids(), target, in_guide=False) for target in ui[ui_index:]]
    return blocks


def _formula_block(block_id: str, item: Mapping[str, Any]) -> Json:
    block: Json = {
        "id": block_id,
        "kind": "formula",
        "range": item["range"],
        **formula_fields(item["formula"]),
    }
    block["instruction"] = item["text"]
    if item.get("stepwise") is False:
        block["stepwise"] = False
    if item.get("notes"):
        block["argument_notes"] = dict(item["notes"])
    return block


def formula_fields(formula: str) -> Json:
    """Phần công thức của khối Nhập công thức: hàm + tham số (vùng, giá trị, biểu thức, hàm con) khi công thức
    đúng là một lời gọi hàm và dựng lại ra đúng nguyên văn; còn lại giữ nguyên văn `formula`."""
    try:
        calls = function_calls(formula)
    except FormulaError:
        calls = ()
    if len(calls) == 1 and calls[0].complete and formula == f"={calls[0].text}":
        arguments = [_argument_block(argument) for argument in calls[0].arguments]
        if all(argument is not None for argument in arguments):
            candidate = {"function": calls[0].name, "arguments": arguments}
            if f"={call_text(candidate)}" == formula:
                return candidate
    return {"formula": formula}


def _argument_block(argument: Any) -> Json | None:
    if argument.kind == "reference":
        return {"range": argument.text, **({"absolute": True} if "$" in argument.text else {})}
    if argument.kind in {"number", "string", "boolean"}:
        return {"value": _literal(argument.text, argument.kind)}
    if argument.kind == "empty":
        return {}
    if argument.kind == "call" and argument.calls[0].complete:
        inner = [_argument_block(a) for a in argument.calls[0].arguments]
        if any(a is None for a in inner):
            return None
        return {"call": {"function": argument.calls[0].name, "arguments": inner}}
    if argument.kind == "expression":
        return {"expression": argument.text}
    return None


def _literal(text: str, kind: str) -> Any:
    if kind == "boolean":
        return text.upper() == "TRUE"
    if kind == "string":
        return text[1:-1].replace('""', '"')
    number = float(text)
    return int(number) if number.is_integer() and "." not in text else number


def _fill_block(block_id: str, item: Mapping[str, Any]) -> Json:
    block: Json = {"id": block_id, "kind": "fill", "from": item["from"], "range": item["range"]}
    if "method" in item:
        block["method"] = item["method"]
    block["instruction"] = item["text"]
    return block


def _check_blocks(checks: list[Json], ids: _BlockIds) -> list[Json]:
    """Điều kiện theo đúng thứ tự: Đã xong → confirm, câu hỏi → question, còn lại gom vào verify liền nhau."""
    blocks: list[Json] = []
    for check in checks:
        kind = check["type"]
        common = {
            **({"check_id": check["id"]} if "id" in check else {}),
            **({"sheet": check["sheet"]} if "sheet" in check else {}),
            **({"description": check["description"]} if "description" in check else {}),
        }
        if kind == "observation_only":
            blocks.append({"id": ids(), "kind": "confirm", "confirm_text": check["confirm_text"], **common})
        elif kind == "learner_answer":
            fields = {key: check[key] for key in ("prompt", "answer", "correct_message", "wrong_message")}
            blocks.append({"id": ids(), "kind": "question", **fields, **common})
        elif blocks and blocks[-1]["kind"] == "verify":
            blocks[-1]["criteria"].append(dict(check))
        else:
            blocks.append({"id": ids(), "kind": "verify", "criteria": [dict(check)]})
    return blocks


def _hint(hint: Mapping[str, Any]) -> Json:
    """Gợi ý cũ giữ nguyên văn (auto = false ở cấp 3, 4)."""
    out: Json = {"text": hint["text"]}
    if "reference_ids" in hint:
        out["reference_ids"] = list(hint["reference_ids"])
    if hint["level"] == 3:
        out["auto"] = False
        out["highlight"] = hint["highlight"]
    if hint["level"] == 4:
        out["auto"] = False
        out["actions"] = list(hint["actions"])
        for key in ("guide", "alternative"):
            if key in hint:
                out[key] = hint[key]
    return out
