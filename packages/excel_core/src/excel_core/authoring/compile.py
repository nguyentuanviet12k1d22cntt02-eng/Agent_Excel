"""Biên dịch tài liệu soạn authoring/1 thành kịch bản chạy tutor-script v1 (soan-thu-cong.md mục 3).

Hàm thuần, tất định: cùng tài liệu ra cùng kịch bản. Mỗi phần của kịch bản nhớ khối sinh ra nó, để lỗi
tầng 1–2 của kịch bản v1 được báo lại đúng khối và trường trên trình soạn.
"""

import dataclasses
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from excel_core.address import AddressError, parse_range
from excel_core.authoring.issues import AuthoringIssue, Code, Level
from excel_core.authoring.schema import authoring_schema_issues
from excel_core.dialog_catalog import dialog_catalog, dialog_instruction
from excel_core.function_catalog import function_catalog
from excel_core.script import validate_script
from excel_core.script.schema import schema_issues

type Json = dict[str, Any]

V1_RANGE = re.compile(r"^\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}(:\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6})?$")
UI_CONTROL = re.compile(r"^[A-Za-z][A-Za-z0-9_]{1,63}$")
GUIDE_CONTROL = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
LINE_PATTERN = {"cols": re.compile(r"^[A-Z]{1,3}$"), "rows": re.compile(r"^[1-9][0-9]{0,6}$")}
AXIS_NAME = {"cols": "cột", "rows": "dòng"}
OPERATION_ACTIONS = ("hide", "unhide", "insert", "delete", "resize")
FUNCTION_NAME = re.compile(r"^[A-Z][A-Z0-9.]{0,30}$")
FILL_METHODS = ("fill_handle", "copy_paste")
MAX_NOTICES = 5
MAX_GUIDE_ITEMS = 20
MAX_CHECKPOINTS = 8
MAX_ACTIONS = 10
GLOBAL_CHECK_TYPES = {"data_unchanged": "Dữ liệu gốc không bị sửa", "is_formula": "Là công thức"}
DEFAULT_CONFIRM_TEXT = "Thực hiện yêu cầu rồi bấm Đã xong để tiếp tục."
DEFAULT_HINTS = {
    1: "Đọc kỹ yêu cầu của bước trước khi làm.",
    2: "Xem lại công cụ cần dùng cho bước này.",
    3: "Làm tại các vị trí được khoanh.",
    4: "Làm lần lượt các thao tác sau.",
}
# Bước không có vùng ô, nút Ribbon nào (ví dụ in): không có gì để khoanh
NOTHING_TO_MARK_HINT = "Làm theo thao tác gia sư đang hướng dẫn."


@dataclass(frozen=True)
class CompileResult:
    script: Json | None  # None khi còn lỗi
    issues: tuple[AuthoringIssue, ...]
    # pointer trong kịch bản v1 → pointer trong tài liệu soạn (phần nào của tài liệu sinh ra phần đó)
    sources: Mapping[str, str] = dataclasses.field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.script is not None

    def authoring_path(self, v1_path: str) -> str:
        """Vị trí trong tài liệu soạn của một vị trí trong kịch bản biên dịch ra ("" nếu không rõ)."""
        return translate(self.sources, v1_path)

    @property
    def errors(self) -> tuple[AuthoringIssue, ...]:
        return tuple(issue for issue in self.issues if issue.level == Level.ERROR)


def compile_authoring(doc: Any, exercise_code: str, revision: int = 1) -> CompileResult:
    """Tài liệu soạn → kịch bản v1. Có lỗi thì `script` là None; cảnh báo không chặn."""
    schema = authoring_schema_issues(doc)
    if schema:
        issues = tuple(
            AuthoringIssue(
                Level.ERROR, Code.SCHEMA_INVALID, issue.path, issue.message, _block_at(doc, issue.path)
            )
            for issue in schema
        )
        return CompileResult(None, issues)
    compiler = _Compiler(doc)
    script = compiler.script(exercise_code, revision)
    if not any(issue.level == Level.ERROR for issue in compiler.issues):
        validation = validate_script(script)
        for code, found in (
            (Code.SCRIPT_SCHEMA, validation.schema_issues),
            (Code.SCRIPT_CROSS_REFERENCE, validation.cross_reference_issues),
        ):
            for issue in found:
                path = compiler.translate(issue.path)
                compiler.error(code, path, issue.message)
    else:
        compiler.check_errors(script)
    issues = tuple(compiler.issues)
    ok = not any(issue.level == Level.ERROR for issue in issues)
    return CompileResult(script if ok else None, issues, dict(compiler.sources))


def translate(sources: Mapping[str, str], v1_path: str) -> str:
    """Pointer trong kịch bản v1 → pointer trong tài liệu soạn (khớp tiền tố dài nhất)."""
    parts = v1_path.split("/")
    for end in range(len(parts), 0, -1):
        prefix = "/".join(parts[:end])
        if prefix in sources:
            return sources[prefix] + "/".join(["", *parts[end:]]) if end < len(parts) else sources[prefix]
    return ""


def block_at(doc: Any, path: str) -> str | None:
    """id khối chứa vị trí `path` của tài liệu soạn (nếu có)."""
    return _block_at(doc, path)


def _block_at(doc: Any, path: str) -> str | None:
    """id khối chứa vị trí `path` (nếu có)."""
    match = re.match(r"^/groups/(\d+)/steps/(\d+)/blocks/(\d+)", path)
    if not match:
        return None
    try:
        g, s, b = (int(x) for x in match.groups())
        block = doc["groups"][g]["steps"][s]["blocks"][b]
    except KeyError, IndexError, TypeError:
        return None
    return block.get("id") if isinstance(block, Mapping) else None


def argument_text(argument: Any) -> str | None:
    """Một tham số của khối Nhập công thức thành chữ trong công thức; {} là bỏ trống; None là chưa nhập
    (vùng, biểu thức trống, hàm con thiếu tên hay tham số)."""
    if not isinstance(argument, dict):
        return None
    if "range" in argument:
        text = _text(argument["range"])
        if not text:
            return None
        sheet, bang, address = text.rpartition("!")
        return f"{sheet}{bang}{address.upper()}"  # giữ nguyên tên trang tính, in hoa địa chỉ
    if "expression" in argument:
        text = _text(argument["expression"]).removeprefix("=")
        return text or None
    if "call" in argument:
        return call_text(argument["call"])
    if "value" not in argument:
        return ""
    value = argument["value"]
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int | float):
        return str(int(value)) if float(value).is_integer() else repr(float(value))
    return '"' + str(value).replace('"', '""') + '"'


def breakdown(where: str, name: str, arguments: Any) -> list[str]:
    """Gợi ý cấp 4 tách nhỏ công thức có hàm con (IF lồng AND/OR, GĐ5 bước 5.8): mở hàm ngoài, gõ lần lượt
    từng tham số (hàm con, điều kiện, giá trị), đóng ngoặc. Không có hàm con thì rỗng (một thao tác là đủ)."""
    items = arguments if isinstance(arguments, list) else []
    if not any(isinstance(a, dict) and "call" in a for a in items):
        return []
    steps = [f"Chọn {where} rồi gõ ={name}("]
    for i, argument in enumerate(items):
        text = argument_text(argument)
        if text is None:
            return []
        if "call" in argument:
            what = f"hàm con {text}"
        elif "expression" in argument:
            what = f"điều kiện {text}"
        elif text == "":
            what = "(bỏ trống)"
        else:
            what = text
        end = " rồi gõ ) và Enter." if i == len(items) - 1 else " rồi gõ dấu ngăn cách tham số."
        steps.append(f"Gõ {what}{end}")
    return steps


def _nested_functions(arguments: Any) -> list[str]:
    """Tên các hàm con (theo thứ tự gặp) để gợi ý cấp 2 nêu cả hàm lồng bên trong."""
    found: list[str] = []
    for argument in arguments if isinstance(arguments, list) else []:
        if isinstance(argument, dict) and isinstance(argument.get("call"), dict):
            found.append(_text(argument["call"].get("function")).upper())
            found += _nested_functions(argument["call"].get("arguments"))
    return found


def call_text(call: Any) -> str | None:
    """Lời gọi hàm (không có dấu =): "AND(B2>=5,C2>=5)"; None khi thiếu tên hàm hoặc tham số."""
    if not isinstance(call, dict):
        return None
    name = _text(call.get("function")).upper()
    if not FUNCTION_NAME.match(name):
        return None
    parts = []
    for argument in call.get("arguments", []):
        text = argument_text(argument)
        if text is None:
            return None
        parts.append(text)
    while parts and parts[-1] == "":
        parts.pop()
    return f"{name}({','.join(parts)})"


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


class _Compiler:
    def __init__(self, doc: Json) -> None:
        self.doc = doc
        self.issues: list[AuthoringIssue] = []
        self.sources: dict[str, str] = {}  # pointer trong kịch bản v1 → pointer trong tài liệu soạn
        self.default_sheet = _text(doc["exercise"].get("sheet"))

    # ------------------------------------------------------------------ báo lỗi

    def report(self, level: Level, code: Code, path: str, message: str) -> None:
        self.issues.append(AuthoringIssue(level, code, path, message, _block_at(self.doc, path)))

    def error(self, code: Code, path: str, message: str) -> None:
        self.report(Level.ERROR, code, path, message)

    def warn(self, code: Code, path: str, message: str) -> None:
        self.report(Level.WARNING, code, path, message)

    def missing(self, path: str, what: str) -> None:
        self.error(Code.FIELD_MISSING, path, f"Chưa nhập {what}.")

    def translate(self, v1_path: str) -> str:
        """Pointer của lỗi trong kịch bản v1 → pointer trong tài liệu soạn (khớp tiền tố dài nhất)."""
        return translate(self.sources, v1_path)

    def check_errors(self, script: Json) -> None:
        """Lỗi của từng điều kiện khi tài liệu còn lỗi khác: báo đủ một lần, không đợi sửa xong mới thấy."""
        known = {issue.path for issue in self.issues if issue.level == Level.ERROR}
        for issue in schema_issues(script, allow_incomplete=False):
            if not re.match(r"^/steps/\d+/checks/\d+", issue.path):
                continue
            path = self.translate(issue.path)
            if not any(path == other or path.startswith(f"{other}/") for other in known):
                self.error(Code.SCRIPT_SCHEMA, path, issue.message)

    # ------------------------------------------------------------------ cả bài

    def script(self, exercise_code: str, revision: int) -> Json:
        doc = self.doc
        exercise = doc["exercise"]
        if not _text(exercise.get("title")):
            self.missing("/exercise/title", "tên bài")
        if not self.default_sheet:
            self.missing("/exercise/sheet", "trang tính làm bài")
        out_exercise: Json = {
            "id": exercise_code,
            "title": _text(exercise.get("title")),
            "sheet": self.default_sheet,
        }
        if summary := _text(exercise.get("summary")):
            out_exercise["summary"] = summary
        if exercise.get("skills"):
            out_exercise["skills"] = list(exercise["skills"])
        self.sources["/exercise"] = "/exercise"

        script: Json = {"schema_version": "1", "exercise": out_exercise, "revision": revision}
        if meta := self.meta():
            script["meta"] = meta
        if "references" in doc:
            script["references"] = [self.reference(i, ref) for i, ref in enumerate(doc["references"])]
        if "global_checks" in doc:
            script["global_checks"] = self.global_checks()
            self.sources["/global_checks"] = "/global_checks"

        steps, sheet_groups = self.groups()
        script["steps"] = steps
        if doc.get("emit_sheet_groups", True) and sheet_groups:
            script["sheet_groups"] = sheet_groups
        self.sources["/sheet_groups"] = "/groups"
        if completion := self.completion():
            script["completion"] = completion
        self.sources["/completion"] = "/completion"
        return script

    def reference(self, index: int, ref: Json) -> Json:
        path = f"/references/{index}"
        self.sources[path] = path
        for field, what in (("kind", "loại nguồn"), ("title", "tên nguồn")):
            if not ref.get(field):
                self.missing(f"{path}/{field}", what)
        return {key: value for key, value in ref.items() if key != "textbook_chunk_id"}

    def meta(self) -> Json:
        """Nguồn gốc của kịch bản cũ giữ nguyên; ghi chú cho người duyệt soạn được, để trống thì bỏ."""
        meta = {key: value for key, value in self.doc.get("meta", {}).items() if key != "notes"}
        if notes := _text(self.doc.get("meta", {}).get("notes")):
            meta["notes"] = notes
        return meta

    def completion(self) -> Json:
        """Màn hình hoàn thành (GĐ7 bước 7.3): lời chúc và tiêu chí, mỗi tiêu chí chọn các bước."""
        completion = self.doc.get("completion", {})
        out: Json = {}
        if message := _text(completion.get("message")):
            out["message"] = message
        criteria: list[Json] = []
        for i, criterion in enumerate(completion.get("criteria", [])):
            path = f"/completion/criteria/{i}"
            text = _text(criterion.get("text"))
            step_ids = [step_id for step_id in criterion.get("step_ids", []) if _text(step_id)]
            if not text:
                self.missing(f"{path}/text", "nội dung tiêu chí hoàn thành")
            if not step_ids:
                self.missing(f"{path}/step_ids", "bước ứng với tiêu chí hoàn thành")
            criteria.append({"text": text, "step_ids": step_ids})
        if criteria:
            out["criteria"] = criteria
        return out

    def global_checks(self) -> list[Json]:
        """Điều kiện toàn bài (GĐ7 bước 7.2): báo loại lạ, thiếu vùng, vùng sai đúng ô trên trình soạn."""
        out: list[Json] = []
        for i, check in enumerate(self.doc["global_checks"]):
            path = f"/global_checks/{i}"
            self.sources[path] = path
            kind = _text(check.get("type"))
            if kind not in GLOBAL_CHECK_TYPES:
                names = " hoặc ".join(f"“{name}”" for name in GLOBAL_CHECK_TYPES.values())
                self.error(Code.SCHEMA_INVALID, f"{path}/type", f"Điều kiện toàn bài chỉ nhận {names}.")
                continue
            text = _text(check.get("range")).upper()
            if not text:
                self.missing(f"{path}/range", "vùng của điều kiện toàn bài")
                continue
            try:
                parse_range(text)
            except AddressError:
                text = ""
            if not V1_RANGE.match(text):
                self.error(
                    Code.RANGE_INVALID,
                    f"{path}/range",
                    f"Địa chỉ {check.get('range')!r} không phải một ô hoặc vùng liền kề kiểu A1.",
                )
                continue
            # Bỏ trường trống của bản đang soạn (trang tính chưa chọn thì dùng trang tính của bài)
            kept = {key: value for key, value in check.items() if value not in ("", None)}
            out.append({**kept, "type": kind, "range": text})
        return out

    def groups(self) -> tuple[list[Json], list[Json]]:
        steps: list[Json] = []
        sheet_groups: list[Json] = []
        seen_steps: set[str] = set()
        seen_blocks: set[str] = set()
        seen_sheets: set[str] = set()
        emit = self.doc.get("emit_sheet_groups", True)
        for g, group in enumerate(self.doc["groups"]):
            gp = f"/groups/{g}"
            sheet = _text(group.get("sheet"))
            if not group["steps"]:
                self.warn(Code.GROUP_EMPTY, gp, "Nhóm trang tính chưa có bước nào, sẽ bị bỏ qua.")
                continue
            if emit and not sheet:
                self.missing(f"{gp}/sheet", "trang tính của nhóm")
            elif emit and sheet in seen_sheets:
                self.error(Code.GROUP_SHEET_DUPLICATE, f"{gp}/sheet", f"Trang tính {sheet} đã có nhóm khác.")
            seen_sheets.add(sheet)
            ids = []
            for s, step in enumerate(group["steps"]):
                sp = f"{gp}/steps/{s}"
                if step["id"] in seen_steps:
                    self.error(Code.STEP_ID_DUPLICATE, f"{sp}/id", f"Mã bước {step['id']} bị trùng.")
                seen_steps.add(step["id"])
                for b, block in enumerate(step["blocks"]):
                    if block["id"] in seen_blocks:
                        self.error(
                            Code.BLOCK_ID_DUPLICATE, f"{sp}/blocks/{b}/id", f"Mã khối {block['id']} bị trùng."
                        )
                    seen_blocks.add(block["id"])
                self.sources[f"/steps/{len(steps)}"] = sp
                steps.append(_StepCompiler(self, step, sp, len(steps), sheet).compile())
                ids.append(step["id"])
            sheet_groups.append({"sheet": sheet, "step_ids": ids})
        if not steps:
            self.error(Code.NO_STEPS, "/groups", "Kịch bản chưa có bước nào.")
        return steps, sheet_groups


class _StepCompiler:
    """Duyệt các khối của một bước theo thứ tự, dựng bước v1 (bảng ở soan-thu-cong.md mục 3.1)."""

    def __init__(self, parent: _Compiler, step: Json, path: str, index: int, sheet: str) -> None:
        self.sheet = sheet  # trang tính của nhóm chứa bước
        self.parent = parent
        self.step = step
        self.path = path
        self.v1 = f"/steps/{index}"
        self.task: str | None = None
        self.task_anchor: Json | None = None
        self.notices: list[Json] = []
        self.guide: list[Json] = []
        self.cells: list[Json] = []
        self.ui: list[Json] = []
        self.checks: list[Json] = []
        self.checkpoints: list[Json] = []
        self.operation: Json | None = None
        self.breakdowns: dict[int, list[str]] = {}  # vị trí guide → các thao tác nhỏ của công thức có hàm con
        self.functions: list[str] = []  # hàm của các khối Nhập công thức, để sinh gợi ý cấp 2

    def source(self, v1_suffix: str, path: str) -> None:
        self.parent.sources[f"{self.v1}{v1_suffix}"] = path

    def compile(self) -> Json:
        parent, step, path = self.parent, self.step, self.path
        if not _text(step.get("title")):
            parent.missing(f"{path}/title", "tên bước")
        for b, block in enumerate(step["blocks"]):
            getattr(self, f"block_{block['kind']}")(block, f"{path}/blocks/{b}")
        self.limits()
        if self.task is None:
            parent.error(Code.TASK_MISSING, f"{path}/blocks", "Bước chưa có khối Yêu cầu bước.")
        # Bước chỉ dùng nút lệnh (in, chọn trang tính…) không cần vùng ô
        if not self.cells and not self.guide:
            parent.error(Code.TARGET_MISSING, f"{path}/blocks", "Bước chưa có vùng ô nào (khối Chọn vùng).")
        if all(check.get("type") == "observation_only" for check in self.checks):
            # Bước chỉ dựa vào nút Đã xong (không điều kiện nào, hoặc chỉ khối Xác nhận): gia sư không biết
            # học viên làm đúng hay chưa. Chỉ nhắc, vì bước quan sát (đọc, nhìn) là hợp lệ.
            parent.warn(
                Code.NO_AUTO_CHECK, path, "Bước chưa có kiểm chứng tự động: học viên chỉ bấm Đã xong."
            )
        if not self.checks:
            self.checks.append({"type": "observation_only", "confirm_text": DEFAULT_CONFIRM_TEXT})
            self.source(f"/checks/{len(self.checks) - 1}", path)

        out: Json = {"id": step["id"], "title": _text(step.get("title")), "task": self.task or ""}
        if self.task_anchor:
            out["task_anchor"] = self.task_anchor
        if self.notices:
            out["notices"] = self.notices
        if self.checkpoints:
            out["checkpoints"] = self.checkpoints
        if step.get("skills"):  # danh sách rỗng: dùng kỹ năng của bài
            out["skills"] = list(step["skills"])
        out["targets"] = {"cells": self.cells, **({"ui": self.ui} if self.ui else {})}
        if not self.cells:
            out["targets"]["sheet"] = self.sheet
        out["checks"] = self.checks
        if "signals" in step:
            out["signals"] = step["signals"]
            self.source("/signals", f"{path}/signals")
        if self.operation is not None:
            out["operation"] = self.operation
        if self.guide:
            out["guide"] = self.guide
        if "feedback" in step:
            out["feedback"] = self.feedback()
        out["hints"] = [self.hint(level) for level in (1, 2, 3, 4)]
        if "reference_ids" in step:
            out["reference_ids"] = list(step["reference_ids"])
            self.source("/reference_ids", f"{path}/reference_ids")
        return out

    def limits(self) -> None:
        parent, path = self.parent, self.path
        if len(self.notices) > MAX_NOTICES:
            parent.error(Code.TOO_MANY_NOTICES, f"{path}/blocks", f"Mỗi bước tối đa {MAX_NOTICES} thông báo.")
        if len(self.guide) > MAX_GUIDE_ITEMS:
            parent.error(
                Code.TOO_MANY_GUIDE_ITEMS,
                f"{path}/blocks",
                f"Mỗi bước tối đa {MAX_GUIDE_ITEMS} thao tác dẫn.",
            )
        if len(self.checkpoints) > MAX_CHECKPOINTS:
            parent.error(
                Code.TOO_MANY_CHECKPOINTS,
                f"{path}/blocks",
                f"Mỗi bước tối đa {MAX_CHECKPOINTS} điểm kiểm tra.",
            )

    # ------------------------------------------------------------------ khối

    def address(self, value: Any, path: str, what: str) -> str | None:
        text = _text(value).upper()
        if not text:
            self.parent.missing(path, what)
            return None
        try:
            parse_range(text)
        except AddressError:
            text = ""
        if not V1_RANGE.match(text):
            self.parent.error(
                Code.RANGE_INVALID, path, f"Địa chỉ {value!r} không phải một ô hoặc vùng liền kề kiểu A1."
            )
            return None
        return text

    def anchor(self, block: Json, path: str) -> Json | None:
        anchor = block.get("anchor") or {}
        if not _text(anchor.get("range")):
            return None
        address = self.address(anchor["range"], f"{path}/anchor/range", "ô hiện thông báo")
        if address is None:
            return None
        return {**({"sheet": anchor["sheet"]} if anchor.get("sheet") else {}), "range": address}

    def block_task(self, block: Json, path: str) -> None:
        if self.task is not None:
            self.parent.error(Code.TASK_DUPLICATE, path, "Mỗi bước chỉ có một khối Yêu cầu bước.")
            return
        text = _text(block.get("text"))
        if not text:
            self.parent.missing(f"{path}/text", "yêu cầu của bước")
        self.task = text
        self.task_anchor = self.anchor(block, path)
        self.source("/task", path)
        self.source("/task_anchor", f"{path}/anchor")

    def block_notice(self, block: Json, path: str) -> None:
        text = _text(block.get("text"))
        if not text:
            self.parent.missing(f"{path}/text", "nội dung thông báo")
            return
        anchor = self.anchor(block, path)
        self.source(f"/notices/{len(self.notices)}", path)
        self.notices.append({"text": text, **({"anchor": anchor} if anchor else {})})

    def add_guide(self, item: Json, path: str) -> None:
        self.source(f"/guide/{len(self.guide)}", path)
        self.guide.append(item)

    def block_sheet(self, block: Json, path: str) -> None:
        sheet = _text(block.get("sheet"))
        if not sheet:
            self.parent.missing(f"{path}/sheet", "trang tính cần mở")
            return
        if block.get("add"):
            # Thêm trang mới: Desktop khoanh nút + rồi khoanh tab vừa thêm (tên mặc định) để nhắc đổi tên
            text = _text(block.get("instruction")) or (
                f"Bấm nút + cạnh các tab ở đáy cửa sổ Excel, nhấp đúp vào tab mới rồi gõ tên {sheet}."
            )
            self.add_guide({"action": "add_sheet", "sheet": sheet, "text": text}, path)
            return
        text = _text(block.get("instruction")) or f"Bấm vào trang tính {sheet} ở đáy cửa sổ Excel."
        self.add_guide({"action": "select_sheet", "sheet": sheet, "text": text}, path)

    def block_range(self, block: Json, path: str) -> None:
        role = block.get("role", "target")
        in_targets = block.get("in_targets", True)
        in_guide = block.get("in_guide", role == "target")
        if not in_targets and not in_guide:
            self.parent.warn(
                Code.BLOCK_UNUSED, path, "Vùng này không vào vùng mục tiêu, cũng không vào luồng."
            )
            return
        address = self.address(block.get("range"), f"{path}/range", "vùng ô")
        if address is None:
            return
        label = _text(block.get("label"))
        if in_targets:
            cell: Json = {"range": address, "role": role}
            if block.get("sheet"):
                cell = {"sheet": block["sheet"], **cell}
            if label:
                cell["label"] = label
            self.source(f"/targets/cells/{len(self.cells)}", path)
            self.cells.append(cell)
        if in_guide:
            text = _text(block.get("instruction")) or f"Chọn vùng {label or address}."
            self.add_guide({"action": "select_cells", "range": address, "text": text}, path)

    def block_ribbon(self, block: Json, path: str) -> None:
        in_targets = block.get("in_targets", True)
        in_guide = block.get("in_guide", True)
        if not in_targets and not in_guide:
            self.parent.warn(
                Code.BLOCK_UNUSED, path, "Nút này không vào vùng mục tiêu, cũng không vào luồng."
            )
            return
        control = _text(block.get("control"))
        tab = _text(block.get("tab"))
        if not control:
            self.parent.missing(f"{path}/control", "mã nút")
            return
        pattern = UI_CONTROL if in_targets else GUIDE_CONTROL
        if not pattern.match(control):
            self.parent.error(Code.CONTROL_INVALID, f"{path}/control", f"Mã nút {control!r} không hợp lệ.")
            return
        if tab and not UI_CONTROL.match(tab):
            self.parent.error(Code.CONTROL_INVALID, f"{path}/tab", f"Mã thẻ {tab!r} không hợp lệ.")
            return
        label = _text(block.get("label"))
        # Cùng một nút bấm nhiều lần trong luồng (mở Format Cells cho từng vùng): mục tiêu chỉ cần một lần
        if in_targets and not any(ui["control"] == control and ui.get("tab", "") == tab for ui in self.ui):
            target: Json = {
                **({"tab": tab} if tab else {}),
                "control": control,
                **({"label": label} if label else {}),
            }
            self.source(f"/targets/ui/{len(self.ui)}", path)
            self.ui.append(target)
        if in_guide:
            observe = block.get("observe", False)
            default = f"Quan sát nút {label or control}." if observe else f"Bấm {label or control}."
            text = _text(block.get("instruction")) or default
            action = "observe" if observe else "click"
            self.add_guide(
                {"action": action, "control": control, **({"tab": tab} if tab else {}), "text": text}, path
            )

    def block_lines(self, block: Json, path: str) -> None:
        axis = block.get("axis")
        if axis not in LINE_PATTERN:
            self.parent.missing(f"{path}/axis", "chọn cột hay dòng")
            return
        lines = self.lines(block, axis, path, "cần chọn")
        if lines is None:
            return
        text = _text(block.get("instruction")) or f"Chọn {AXIS_NAME[axis]} {', '.join(lines)}."
        self.add_guide({"action": "select", "axis": axis, "lines": lines, "text": text}, path)

    def lines(self, block: Json, axis: str, path: str, purpose: str) -> list[str] | None:
        """Danh sách cột (chữ in hoa) hoặc dòng (số) của khối; sai thì báo lỗi và trả None."""
        lines = [_text(line).upper() for line in block.get("lines", []) if _text(line)]
        if not lines:
            self.parent.missing(f"{path}/lines", f"các {AXIS_NAME[axis]} {purpose}")
            return None
        wrong = [line for line in lines if not LINE_PATTERN[axis].match(line)]
        if wrong or len(set(lines)) != len(lines):
            what = (
                f"{AXIS_NAME[axis]} {', '.join(wrong)} không hợp lệ"
                if wrong
                else f"{AXIS_NAME[axis]} bị trùng"
            )
            self.parent.error(Code.RANGE_INVALID, f"{path}/lines", f"Danh sách {what}.")
            return None
        return lines

    def block_operation(self, block: Json, path: str) -> None:
        action, axis = block.get("action"), block.get("axis")
        if action not in OPERATION_ACTIONS:
            self.parent.missing(f"{path}/action", "thao tác (ẩn, hiện, chèn, xóa, đổi kích thước)")
            return
        if axis not in LINE_PATTERN:
            self.parent.missing(f"{path}/axis", "thao tác trên cột hay dòng")
            return
        lines = self.lines(block, axis, path, "của thao tác")
        if lines is None:
            return
        operation: Json = {"action": action, "axis": axis, "lines": lines}
        if action == "insert":
            if len(lines) != 1:
                self.parent.error(
                    Code.RANGE_INVALID,
                    f"{path}/lines",
                    f"Chèn: chỉ ghi một {AXIS_NAME[axis]} (chèn vào trước {AXIS_NAME[axis]} đó).",
                )
                return
            if block.get("count", 1) != 1:
                operation["count"] = block["count"]
        if action == "resize":
            sizes = {_text(key).upper(): value for key, value in (block.get("sizes") or {}).items()}
            missing = [line for line in lines if not isinstance(sizes.get(line), int | float)]
            if missing:
                self.parent.missing(f"{path}/sizes", f"kích thước mong đợi của {', '.join(missing)}")
                return
            operation["sizes"] = {line: sizes[line] for line in lines}
        self.set_operation(operation, path)

    def block_formula(self, block: Json, path: str) -> None:
        address = self.address(block.get("range"), f"{path}/range", "ô nhập công thức")
        if address is None:
            return
        formula = self.formula_text(block, path)
        if formula is None:
            return
        label = _text(block.get("label"))
        if block.get("in_targets", True):
            self.add_cell(block, address, label, path)
        text = _text(block.get("instruction")) or f"Chọn {label or f'ô {address}'}, gõ {formula} rồi Enter."
        if not _text(block.get("instruction")) and _text(block.get("function")):
            steps = breakdown(
                label or f"ô {address}", _text(block["function"]).upper(), block.get("arguments", [])
            )
            if steps:
                self.breakdowns[len(self.guide)] = steps
        item = {"action": "enter_formula", "range": address, "formula": formula, "text": text}
        if block.get("stepwise") is False:
            item["stepwise"] = False  # mặc định Desktop dẫn từng bước nhỏ lúc gõ (T7.7)
        notes = {key: _text(text) for key, text in (block.get("argument_notes") or {}).items() if _text(text)}
        if notes:
            item["notes"] = notes  # ý nghĩa tham số, ghép vào bước nhỏ gõ tham số đó
        self.add_guide(item, path)

    def formula_text(self, block: Json, path: str) -> str | None:
        """Công thức cú pháp tiếng Anh từ hàm và tham số; không có hàm thì lấy nguyên văn `formula`."""
        name = _text(block.get("function")).upper()
        if not name:
            raw = _text(block.get("formula"))
            if not raw:
                self.parent.missing(f"{path}/function", "hàm cần nhập")
                return None
            return raw if raw.startswith("=") else f"={raw}"
        if not FUNCTION_NAME.match(name):
            self.parent.error(Code.FIELD_MISSING, f"{path}/function", f"Tên hàm {name!r} không hợp lệ.")
            return None
        if name not in function_catalog():
            self.parent.warn(
                Code.FUNCTION_UNKNOWN,
                f"{path}/function",
                f"Hàm {name} chưa có trong danh mục hàm của môn học.",
            )
        for i, argument in enumerate(block.get("arguments", [])):
            if argument_text(argument) is None:
                self.parent.missing(f"{path}/arguments/{i}", f"tham số thứ {i + 1}")
                return None
        self.functions.append(name)
        self.functions += _nested_functions(block.get("arguments", []))
        return f"={call_text({'function': name, 'arguments': block.get('arguments', [])})}"

    def block_fill(self, block: Json, path: str) -> None:
        source = self.address(block.get("from"), f"{path}/from", "ô nguồn")
        target = self.address(block.get("range"), f"{path}/range", "vùng đích")
        if source is None or target is None:
            return
        method = block.get("method", "fill_handle")
        if method not in FILL_METHODS:
            self.parent.missing(f"{path}/method", "cách sao chép")
            return
        label = _text(block.get("label"))
        if block.get("in_targets", True):
            self.add_cell(block, target, label, path)
        where = label or target
        default = (
            f"Kéo nút điền ở góc dưới phải ô {source} tới hết {where}."
            if method == "fill_handle"
            else f"Sao chép ô {source} (Ctrl+C), chọn {where} rồi dán (Ctrl+V)."
        )
        text = _text(block.get("instruction")) or default
        item: Json = {"action": "fill", "from": source, "range": target}
        if method != "fill_handle":
            item["method"] = method
        self.add_guide({**item, "text": text}, path)

    def block_dialog(self, block: Json, path: str) -> None:
        """Thao tác trong hộp thoại: mã hộp thoại, tab, điều khiển phải có trong danh mục dialogs.json."""
        parent = self.parent
        dialog_id = _text(block.get("dialog"))
        if not dialog_id:
            parent.missing(f"{path}/dialog", "hộp thoại")
            return
        info = dialog_catalog().get(dialog_id)
        if info is None:
            parent.error(
                Code.CONTROL_INVALID, f"{path}/dialog", f"Hộp thoại {dialog_id!r} chưa có trong danh mục."
            )
            return
        tab_id, control_id = _text(block.get("tab")), _text(block.get("control"))
        if not tab_id and not control_id:
            parent.missing(f"{path}/control", "tab hoặc điều khiển trong hộp thoại")
            return
        if tab_id and info.tab(tab_id) is None:
            parent.error(
                Code.CONTROL_INVALID, f"{path}/tab", f"Hộp thoại {info.label} không có tab {tab_id!r}."
            )
            return
        control = info.control(control_id) if control_id else None
        if control_id and control is None:
            parent.error(
                Code.CONTROL_INVALID,
                f"{path}/control",
                f"Hộp thoại {info.label} không có điều khiển {control_id!r}.",
            )
            return
        if control is not None and tab_id and control.tab not in (None, tab_id):
            parent.error(
                Code.CONTROL_INVALID, f"{path}/tab", f"Điều khiển {control.label} không nằm ở tab {tab_id!r}."
            )
            return
        text = _text(block.get("instruction")) or dialog_instruction(info, tab_id or None, control_id or None)
        item: Json = {"action": "dialog", "dialog": info.id}
        if tab_id:
            item["tab"] = tab_id
        if control_id:
            item["control"] = control_id
        self.add_guide({**item, "text": text}, path)

    def add_cell(self, block: Json, address: str, label: str, path: str) -> None:
        cell: Json = {"range": address, "role": "target"}
        if block.get("sheet"):
            cell = {"sheet": block["sheet"], **cell}
        if label:
            cell["label"] = label
        self.source(f"/targets/cells/{len(self.cells)}", path)
        self.cells.append(cell)

    def set_operation(self, operation: Json, path: str) -> None:
        if self.operation is not None:
            self.parent.error(Code.OPERATION_DUPLICATE, path, "Mỗi bước chỉ có một thao tác cấu trúc.")
            return
        self.operation = operation
        self.source("/operation", path)

    def add_checks(self, checks: Iterable[Json], path: str) -> list[str]:
        ids = []
        for j, check in enumerate(checks):
            self.source(f"/checks/{len(self.checks)}", f"{path}/{j}")
            self.checks.append(check)
            if "id" in check:
                ids.append(check["id"])
        return ids

    def with_progress(self, criteria: Iterable[Json]) -> list[Json]:
        """Điều kiện "đã làm đủ chuỗi thao tác" (bước ghi bằng làm mẫu) chưa ghi số thao tác: là số thao tác
        dẫn đứng trước khối (Red Flag giữa luồng: các thao tác trước cờ; Kiểm chứng cuối bước: cả chuỗi)."""
        return [
            {**c, "through": len(self.guide)} if c.get("type") == "actions_done" and "through" not in c else c
            for c in criteria
        ]

    def block_checkpoint(self, block: Json, path: str) -> None:
        criteria = [
            {**criterion, "id": criterion.get("id") or f"{block['id']}_{j + 1}"}
            for j, criterion in enumerate(self.with_progress(block.get("criteria", [])))
        ]
        ids = [*self.add_checks(criteria, f"{path}/criteria"), *block.get("uses", [])]
        if not ids:
            self.parent.error(
                Code.CHECKPOINT_EMPTY, f"{path}/criteria", "Điểm kiểm tra chưa có tiêu chí nào."
            )
            return
        message = _text(block.get("pass_message"))
        if not message:
            self.parent.missing(f"{path}/pass_message", "câu báo khi đạt")
            return
        gate: Json = {"after": len(self.guide), "checks": ids, "pass_message": message}
        if _text(block.get("fail_message")):
            gate["fail_message"] = _text(block["fail_message"])
        here = f"/checkpoints/{len(self.checkpoints)}"
        self.source(here, path)
        # Lỗi ở từng id của cờ: id tự sinh trỏ về tiêu chí, id dùng thêm trỏ về ô "uses"
        own = len(criteria)
        for k in range(len(ids)):
            field = f"criteria/{k}" if k < own else f"uses/{k - own}"
            self.source(f"{here}/checks/{k}", f"{path}/{field}")
        self.checkpoints.append(gate)

    def block_verify(self, block: Json, path: str) -> None:
        criteria = self.with_progress(block.get("criteria", []))
        if not criteria:
            self.parent.warn(Code.VERIFY_EMPTY, path, "Khối Kiểm chứng chưa có điều kiện nào.")
        self.add_checks(criteria, f"{path}/criteria")

    def common(self, block: Json) -> Json:
        return {
            **({"id": block["check_id"]} if block.get("check_id") else {}),
            **({"sheet": block["sheet"]} if block.get("sheet") else {}),
            **({"description": block["description"]} if block.get("description") else {}),
        }

    def block_confirm(self, block: Json, path: str) -> None:
        text = _text(block.get("confirm_text"))
        if not text:
            self.parent.missing(f"{path}/confirm_text", "câu nhắc cạnh nút Đã xong")
            return
        self.source(f"/checks/{len(self.checks)}", path)
        self.checks.append({"type": "observation_only", **self.common(block), "confirm_text": text})

    def block_question(self, block: Json, path: str) -> None:
        fields = {
            "prompt": "câu hỏi",
            "answer": "câu trả lời đúng",
            "correct_message": "lời khen khi đúng",
            "wrong_message": "lời giải thích khi sai",
        }
        values = {field: _text(block.get(field)) for field in fields}
        for field, what in fields.items():
            if not values[field]:
                self.parent.missing(f"{path}/{field}", what)
        if not all(values.values()):
            return
        self.source(f"/checks/{len(self.checks)}", path)
        self.checks.append({"type": "learner_answer", **self.common(block), **values})

    def block_raw(self, block: Json, path: str) -> None:
        for j, item in enumerate(block.get("guide_items", [])):
            self.add_guide(item, f"{path}/guide_items/{j}")
        self.add_checks(block.get("checks", []), f"{path}/checks")
        if "operation" in block:
            self.set_operation(block["operation"], f"{path}/operation")

    # ------------------------------------------------------------------ gợi ý, phản hồi

    def feedback(self) -> list[Json]:
        out = []
        for i, item in enumerate(self.step["feedback"]):
            path = f"{self.path}/feedback/{i}"
            if not item.get("code") or not _text(item.get("message")):
                self.parent.missing(path, "mã lỗi và lời phản hồi")
                continue
            self.source(f"/feedback/{len(out)}", path)
            out.append(dict(item))
        return out

    def hint(self, level: int) -> Json:
        hint = self.step.get("hints", {}).get(str(level), {})
        path = f"{self.path}/hints/{level}"
        self.source(f"/hints/{level - 1}", path)
        auto = hint.get("auto", True)
        text = _text(hint.get("text"))
        if not text and level == 2 and self.functions:
            # Gợi ý công cụ sinh từ danh mục hàm khi bước có khối Nhập công thức
            catalog = function_catalog()
            names = list(dict.fromkeys(self.functions))
            text = " ".join(
                f"Dùng hàm {n}: {catalog[n].description}" if n in catalog else f"Dùng hàm {n}." for n in names
            )
        if not text:
            # Cấp 3, 4 tự sinh thì câu dẫn chung là đủ; cấp 1, 2 là lời sư phạm giảng viên phải viết
            if level <= 2 or not auto:
                self.parent.warn(
                    Code.HINT_DEFAULT_TEXT, path, f"Gợi ý cấp {level} còn trống, đang dùng câu mặc định."
                )
            text = DEFAULT_HINTS[level] if level != 3 or self.highlight() else NOTHING_TO_MARK_HINT
        out: Json = {"level": level, "text": text}
        if "reference_ids" in hint:
            out["reference_ids"] = list(hint["reference_ids"])
        if level == 3:
            out["highlight"] = self.highlight() if auto else list(hint.get("highlight", []))
            if not out["highlight"] and not auto and self.highlight():
                self.parent.missing(f"{path}/highlight", "vị trí cần khoanh của gợi ý cấp 3")
        if level == 4:
            if auto:
                actions = [
                    action
                    for i, item in enumerate(self.guide)
                    for action in self.breakdowns.get(i, [item["text"]])
                ] or [self.task or DEFAULT_HINTS[4]]
                if len(actions) > MAX_ACTIONS:
                    self.parent.warn(
                        Code.HINT_ACTIONS_TRUNCATED,
                        path,
                        f"Gợi ý cấp 4 chỉ liệt kê {MAX_ACTIONS} thao tác đầu.",
                    )
                out["actions"] = actions[:MAX_ACTIONS]
            else:
                out["actions"] = list(hint.get("actions", []))
                if not out["actions"]:
                    self.parent.missing(f"{path}/actions", "các thao tác của gợi ý cấp 4")
            for key in ("guide", "alternative"):
                if key in hint:
                    out[key] = hint[key]
        return out

    def highlight(self) -> list[Json]:
        cells = [cell for cell in self.cells if cell["role"] == "target"] or self.cells[:1]
        marks: list[Json] = [{"cells": {k: v for k, v in cell.items() if k != "label"}} for cell in cells]
        marks += [{"ui": {k: v for k, v in target.items() if k != "label"}} for target in self.ui]
        return marks
