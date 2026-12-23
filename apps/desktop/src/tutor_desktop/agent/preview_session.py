"""Phiên chạy thử kịch bản trên Excel (chế độ giảng viên, GĐ7).

Giảng viên làm bài như học viên; phiên giữ bước hiện tại, chấm bằng `excel_core.checks` trên snapshot đọc từ
Excel đang mở (cùng điều kiện, cùng snapshot tham chiếu như Desktop của học viên), tự chuyển bước khi đạt.
Gợi ý do giảng viên bấm xin từng cấp, hoặc tự lên cấp theo tín hiệu của bước (`signals`: dừng quá
`idle_seconds`, tối đa `max_auto_level`, mã trong `immediate_codes` phản hồi ngay; agent/hint_policy.py).
Phần còn lại của luật gợi ý (đếm lần sai, fading theo kỹ năng) là Teaching Agent, T7.5.

Kịch bản theo quy trình (bước có `operation`): phiên biết trạng thái mong đợi trước/sau từng bước (làm lần
lượt các thao tác trên file đề). Bài làm khác cả hai (bấm nhầm lệnh: ẩn nhầm cột, chèn nhầm chỗ) thì báo
lệch kèm chỗ sai; học viên hoàn tác (Ctrl+Z) về trạng thái trước một bước đã qua thì quay lui về bước đó.

Vòng lặp giữa các bước (mỗi bước là một quy trình con): bước đạt thì sang bước kế tiếp chưa xong; đang làm
bước sau mà kết quả của một bước đã xong bị phá (xóa ô, bỏ gộp, sửa sai) thì quay lại bước đó để dẫn làm lại,
sửa xong thì đi tiếp tới bước chưa xong. Chỉ canh điều kiện chấm được trên file và vùng không bước sau nào
đổi tiếp (bước sau ghi đè cùng ô là chủ ý của bài, không phải lệch).

Bước soạn bằng cách làm mẫu (điều kiện `actions_done`, T6.13): đạt khi làm đủ chuỗi thao tác đã ghi theo đúng
thứ tự (agent/action_chain.py); luồng giám sát đưa vào vùng chọn và lần bấm đã nhận ra.

Chỉ là logic, không gọi COM hay giao diện: luồng giám sát đưa snapshot vào, cửa sổ gia sư đọc trạng thái ra.
"""

import contextlib
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from excel_core.address import AddressError, CellRange, parse_range
from excel_core.authoring.record import Action
from excel_core.checks import (
    CheckContext,
    CheckResult,
    CheckStatus,
    PrintJob,
    actions_done,
    code_descriptions,
    dialog_opened,
    learner_answer,
    observation_only,
    printed_to_pdf,
    range_selected,
    read_requests,
    run_check,
)
from excel_core.formula import FormulaError, all_calls
from excel_core.procedure import ProcedureError, deviation, structure_changes
from excel_core.script.self_check import is_procedure, procedure_sheets, step_sheet, step_states
from excel_core.snapshot import (
    PropertyGroup,
    RangeRequest,
    ReadRequest,
    WorkbookSnapshot,
    merge_requests,
    snapshot_from_dict,
)
from tutor_desktop.agent.action_chain import ActionChain
from tutor_desktop.agent.guide import ADD_SHEET, GuideItem, has_sheet, localize_text, parse_guide
from tutor_desktop.agent.hint_policy import IdleClock, StepSignals, immediate_code

MAX_HINT_LEVEL = 4
LOCATION_LEVEL = 3  # cấp "chỉ vị trí": khoanh vùng ô, nút trên Excel
CONFIRMATION_CHECK = "observation_only"
FLAG_CELL_LIMIT = 12  # Red Flag khoanh tối đa bấy nhiêu ô sai cùng lúc
GATE_FAILED_MESSAGE = "Kết quả chưa đúng ở các ô khoanh đỏ. Sửa đúng những ô đó, không cần làm lại từ đầu."
GATE_UNVERIFIED_MESSAGE = "Gia sư chưa kiểm chứng được kết quả trên Excel đang mở nên chưa tính là đạt."
GATE_VIOLATION_MESSAGE = "Bài đang có thay đổi không được phép: bấm Ctrl+Z để hoàn tác trước khi kiểm tra."
# Mỗi lượt đọc chỉ đọc lại chừng này điều kiện của bước đã xong (xoay vòng): đọc định dạng qua COM chậm, đọc
# hết mọi bước đã xong thì bài dài (THVP02 Bài 14, 38 bước) mất tới 20 s mỗi lượt ở cuối bài
GUARD_BATCH = 8
NOTICE_LABEL_LIMIT = 60  # nhãn thông báo trên Excel: dài hơn thì rút gọn, câu đủ vẫn ở cửa sổ gia sư
# Điều kiện dựa vào thao tác trong phiên (bấm Đã xong, trả lời, chọn vùng, in): không chấm lại được trên file
# nên không dùng để phát hiện bước đã xong bị phá.
SESSION_CHECKS = frozenset(
    {
        observation_only.TYPE,
        learner_answer.TYPE,
        range_selected.TYPE,
        printed_to_pdf.TYPE,
        dialog_opened.TYPE,
        actions_done.TYPE,
    }
)

type Script = Mapping[str, Any]


@dataclass(frozen=True)
class CheckState:
    index: int
    check: Mapping[str, Any]
    result: CheckResult

    @property
    def status(self) -> CheckStatus:
        return self.result.status


@dataclass(frozen=True)
class Highlight:
    """Một vùng khoanh trên Excel: vùng ô (`range`) hoặc nút Ribbon (`control`, kèm `tab` chứa nút)."""

    label: str
    range: str | None = None
    sheet: str | None = None
    control: str | None = None
    tab: str | None = None
    role: str = "target"  # target | source (vùng của bước) | hint (gợi ý cấp 3) | notice (vị trí thông báo)


class GateState(StrEnum):
    """Kết quả Red Flag (điểm kiểm tra) của bước."""

    PASSED = "passed"  # đủ bằng chứng: hoàn thành bước, dừng hướng dẫn
    FAILED = "failed"  # có điều kiện không đạt: chỉ đúng ô sai để sửa
    UNVERIFIED = "unverified"  # chưa chấm được: không bao giờ tự tính là đạt


@dataclass(frozen=True)
class Gate:
    state: GateState
    message: str
    flagged: tuple[Highlight, ...] = ()


@dataclass(frozen=True)
class Evaluation:
    step_index: int  # bước đã chấm (trước khi chuyển bước)
    checks: tuple[CheckState, ...]
    status: CheckStatus
    global_violations: tuple[CheckState, ...]  # điều kiện toàn bài không đạt: gia sư nhắc ngay
    # Phản hồi theo mã lỗi của điều kiện chưa đạt đầu tiên; `immediate: True` khi mã thuộc immediate_codes
    feedback: Mapping[str, Any] | None
    advanced: bool  # bước vừa đạt và đã chuyển sang bước sau
    finished: bool
    deviation: tuple[str, ...] = ()  # quy trình: chỗ bài làm khác cả trước lẫn sau bước (bấm nhầm lệnh)
    rewound_to: int | None = None  # phiên đã lùi về bước này (hoàn tác quy trình, hoặc kết quả bị phá)
    regressed: bool = False  # lùi vì kết quả của bước đã xong vừa bị phá (không phải hoàn tác quy trình)
    gate: Gate | None = None  # Red Flag của bước vừa chấm (None: bước không có hoặc chưa tới lúc gắn cờ)


def _status(states: Sequence[CheckState]) -> CheckStatus:
    if any(s.status == CheckStatus.FAILED for s in states):
        return CheckStatus.FAILED
    if any(s.status == CheckStatus.NOT_EVALUABLE for s in states):
        return CheckStatus.NOT_EVALUABLE
    return CheckStatus.PASSED


def _box(check: Mapping[str, Any]) -> CellRange | None:
    try:
        return parse_range(check["range"]) if isinstance(check.get("range"), str) else None
    except AddressError:
        return None


class PreviewSession:
    """Trạng thái một lần chạy thử: bước hiện tại, cấp gợi ý đã xin, các bước đã đạt."""

    def __init__(
        self,
        script: Script,
        references: Mapping[str, Mapping[str, Any]],
        layout_starter: WorkbookSnapshot | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """`layout_starter`: snapshot cả vùng đang dùng của file đề (giá trị + cấu trúc, từ A1), để dựng trạng
        thái mong đợi của kịch bản theo quy trình; không có thì không báo lệch, không quay lui.
        `clock`: đồng hồ tính giây cho tín hiệu dừng (test truyền đồng hồ giả)."""
        self.clock = clock
        # Dấu phân cách tham số của Excel đang chạy (dấu thập phân "," thì là ";"): mẫu công thức trong
        # lời dẫn, gợi ý hiện theo dấu này để học viên gõ theo được (spike S1). Cửa sổ chạy thử đặt khi mở.
        self.list_separator = ","
        self.script = script
        self.sheet: str = script["exercise"]["sheet"]
        self.starter = snapshot_from_dict(references["starter"]) if "starter" in references else None
        self.solution = snapshot_from_dict(references["solution"]) if "solution" in references else None
        self.states: dict[str, tuple[WorkbookSnapshot, WorkbookSnapshot]] = {}
        self.layout_boxes: dict[str, CellRange] = {}
        if layout_starter is not None and is_procedure(script):
            try:
                self.states = step_states(script, layout_starter, self.solution or layout_starter)
            except ProcedureError:
                self.states = {}
            for sheet in procedure_sheets(script):
                boxes = [
                    parse_range(read.range)
                    for before, after in self.states.values()
                    for state in (before, after)
                    for read in (state.sheets[sheet].read_ranges if sheet in state.sheets else ())
                ]
                if boxes:
                    self.layout_boxes[sheet] = CellRange(
                        1, 1, max(b.max_col for b in boxes), max(b.max_row for b in boxes)
                    )
        self.index = 0
        self.hint_level = 0
        self.done: set[str] = set()
        self.changes_in_step = 0
        self.printed_to_pdf = False
        self.print_job: PrintJob | None = None
        self.opened_dialogs: set[str] = set()
        self._guard_turn = 0  # vị trí bắt đầu của phần điều kiện bước đã xong được đọc lượt này
        self.confirmed = False
        self.ready_to_confirm = False
        self._number_format_ready = False
        self.answer = ""
        self.gate: Gate | None = None  # Red Flag cuối luồng đang chặn (chưa đạt / chưa kiểm chứng)
        self.guide_start = 0  # số thao tác đầu của guide đã có cờ đạt xác nhận: không dẫn lại
        # Ô các trang tính ở lần chấm đầu của bước: bài làm khác đi mới là bằng chứng học viên đã thao tác
        # (Excel không báo sự kiện sửa ô khi chỉ đổi định dạng nên không dựa riêng vào changes_in_step).
        self._baseline: dict[str, Any] | None = None
        # Đoạn cuối của luồng (sau cờ giữa đã đạt): trạng thái bài lúc học viên vừa tới đoạn đó
        self._segment: tuple[int, dict[str, Any]] | None = None
        self.selection_epoch = 0
        self.selected_ranges: set[tuple[str, str]] = set()
        self.idle = IdleClock(StepSignals.of(self.current_step), clock())
        self.chain = self._new_chain()

    # ------------------------------------------------------------ bước
    @property
    def steps(self) -> Sequence[Mapping[str, Any]]:
        return self.script["steps"]

    @property
    def finished(self) -> bool:
        return self.index >= len(self.steps)

    @property
    def current_step(self) -> Mapping[str, Any] | None:
        return None if self.finished else self.steps[self.index]

    @property
    def current_sheet(self) -> str:
        """Trang tính của vùng làm bài chính ở bước hiện tại."""
        step = self.current_step
        if step is None:
            return self.sheet
        return step_sheet(step, self.sheet)

    @property
    def work_sheets(self) -> tuple[str, ...]:
        """Trang tính học viên được đứng khi làm bước hiện tại: trang chính trước, rồi trang của các vùng khác
        của bước (vùng nguồn ở trang khác). Đứng ở trang khác là lệch: gia sư chỉ về trang chính."""
        step = self.current_step
        if step is None:
            return ()
        cells = step["targets"]["cells"]
        return tuple(
            dict.fromkeys([self.current_sheet, *(cell.get("sheet") or self.sheet for cell in cells)])
        )

    def go_to(self, index: int) -> None:
        self.selection_epoch += 1
        self.selected_ranges.clear()
        self.opened_dialogs.clear()
        # Mỗi bước in cần một lần in của chính nó: lần in ở bước trước không tính cho bước sau
        self.printed_to_pdf, self.print_job = False, None
        self.index = max(0, min(index, len(self.steps)))
        self.hint_level = 0
        self.changes_in_step = 0
        self.confirmed = False
        self.ready_to_confirm = False
        self._number_format_ready = False
        self.answer = ""
        self.gate = None
        self.guide_start = 0
        self._baseline = None
        self._segment = None
        self.idle = IdleClock(StepSignals.of(self.current_step), self.clock())
        self.chain = self._new_chain()

    def _new_chain(self) -> ActionChain | None:
        """Bước đạt bằng chuỗi thao tác (có điều kiện `actions_done`): theo dõi từ thao tác đầu."""
        step = self.current_step
        if step is None or not any(check["type"] == actions_done.TYPE for check in step["checks"]):
            return None
        # Red Flag kiểm kết quả trên file (giá trị vừa gõ): chuỗi chờ ở đó tới khi cờ đạt
        types = {check.get("id"): check["type"] for check in step["checks"]}
        stops = [
            checkpoint["after"]
            for checkpoint in step.get("checkpoints", [])
            if any(types.get(check_id) != actions_done.TYPE for check_id in checkpoint["checks"])
        ]
        return ActionChain(parse_guide(step, self.list_separator), step_sheet(step, self.sheet), stops)

    def note_click(self, action: Action) -> bool:
        """Lần bấm học viên vừa làm trên Excel. True khi chuỗi thao tác của bước tiến hoặc lùi."""
        if self.chain is None or not self.chain.note_click(action):
            return False
        self.idle.activity(self.clock())
        return True

    def note_chain_selection(self, sheet: str, address: str) -> bool:
        """Vùng chọn vừa đổi (sự kiện của Excel). True khi chuỗi thao tác của bước tiến hoặc lùi."""
        if self.chain is None or not self.chain.note_selection(sheet, address):
            return False
        self.idle.activity(self.clock())
        return True

    @property
    def guide_active_index(self) -> int | None:
        """Chỗ đang dẫn do phiên quyết định: bước làm theo chuỗi thì là thao tác kế tiếp của chuỗi (tính từ
        thao tác đầu chưa có cờ xác nhận); không thì vùng nhập sau khi định dạng số đã đạt."""
        if self.chain is not None:
            items = self.guide()
            if items:
                return max(0, min(self.chain.progress - self.guide_start, len(items) - 1))
        return self.entry_guide_index

    def skip(self) -> None:
        self.go_to(self.index + 1)

    def back(self) -> None:
        self.go_to(self.index - 1)

    def restart(self) -> None:
        self.done.clear()
        self.go_to(0)

    # ------------------------------------------------------------ đọc và chấm
    def _checks(self) -> list[Mapping[str, Any]]:
        step = self.current_step
        return [*self.script.get("global_checks", []), *(step["checks"] if step else [])]

    def read_request(self) -> ReadRequest:
        """Phần cần đọc trên Excel đang mở: điều kiện toàn bài và điều kiện của bước hiện tại; bước quy trình
        đọc thêm giá trị và cấu trúc cả bảng để so với trạng thái mong đợi."""
        guarded = [check for _, check in self._guard_window()]
        request = read_requests([*self._checks(), *guarded], self.sheet).get("current") or ReadRequest()
        if self.layout_boxes and self._procedural(self.current_step):
            groups = frozenset({PropertyGroup.VALUES, PropertyGroup.STRUCTURE})
            request = merge_requests(
                [
                    request,
                    *(RangeRequest(sheet, str(box), groups) for sheet, box in self.layout_boxes.items()),
                ]
            )
        if self.chain is not None:
            # Thao tác nhập, sao chép công thức của chuỗi: xong khi ô đã có công thức
            sheet = self.current_sheet
            formulas = frozenset({PropertyGroup.FORMULAS})
            reads = [
                RangeRequest(sheet, item.range, formulas)
                for item in self.chain.items
                if item.action in {"enter_formula", "fill"} and item.range
            ]
            request = merge_requests([request, *reads])
        return request

    def _chain_work_done(self, item: GuideItem, current: WorkbookSnapshot) -> bool:
        if item.action == ADD_SHEET:
            return has_sheet(current.sheet_names, item.sheet or "")
        if not item.range or self.current_sheet not in current.sheets:
            return False
        sheet = current.sheets[self.current_sheet]
        try:
            cells = list(parse_range(item.range).cells())
        except AddressError:
            return False
        if item.action == "enter_formula":
            cells = cells[:1]
        return all(sheet.cell(address).formula for address in cells)

    def _procedural(self, step: Mapping[str, Any] | None) -> bool:
        return step is not None and "operation" in step and step["id"] in self.states

    # ------------------------------------------------------------ dẫn từng bước
    def guide(self) -> tuple[GuideItem, ...]:
        """Dùng cùng chuỗi thao tác ở cấp chỉ vị trí và cấp hướng dẫn chi tiết."""
        if self.hint_level >= LOCATION_LEVEL:
            detailed = parse_guide(self._raw_hint(MAX_HINT_LEVEL), self.list_separator)
            if detailed:
                return detailed
        return parse_guide(self.current_step, self.list_separator)[self.guide_start :]

    def _formulas(self) -> list[str]:
        """Mẫu công thức của bước và các hàm con bên trong (gợi ý cấp 4 tách nhỏ IF lồng AND, GĐ5 bước 5.8),
        dài trước để thay cả công thức trước khi thay phần hàm con."""
        step = self.current_step or {}
        found: list[str] = []
        for item in step.get("guide", []):
            formula = item.get("formula")
            if not isinstance(formula, str):
                continue
            found.append(formula)
            with contextlib.suppress(FormulaError):
                found += [call.text for call in all_calls(formula)[1:] if call.complete]
        return sorted(dict.fromkeys(found), key=len, reverse=True)

    def guiding(self, show_targets: bool = False) -> bool:
        """Theo dõi chuỗi thao tác khi cần hiện khung hoặc mở câu hỏi sau vùng chọn."""
        return (
            (not self.ready_to_confirm or self.entry_guide_index is not None)
            and bool(self.guide())
            and (self.question is not None or show_targets or self.hint_level >= LOCATION_LEVEL)
        )

    @property
    def entry_guide_index(self) -> int | None:
        """Vị trí chỉ vùng nhập sau khi mọi kiểm tra định dạng số đã đạt."""
        if not self._number_format_ready:
            return None
        items = self.guide()
        if (
            len(items) > 1
            and items[-1].action == "select_cells"
            and any(item.action == "click" for item in items[:-1])
        ):
            return len(items) - 1
        return None

    @property
    def confirmation(self) -> Mapping[str, Any] | None:
        """Điều kiện tự xác nhận của bước đang làm."""
        step = self.current_step
        if step is None:
            return None
        return next((check for check in step["checks"] if check["type"] == CONFIRMATION_CHECK), None)

    @property
    def question(self) -> Mapping[str, Any] | None:
        """Điều kiện trả lời của bước hiện tại, nếu có."""
        step = self.current_step
        return next((c for c in step["checks"] if c["type"] == learner_answer.TYPE), None) if step else None

    @property
    def answer_correct(self) -> bool:
        """Câu đã gửi có đúng với đáp án trong kịch bản."""
        question = self.question
        return question is not None and learner_answer.matches(question, self.answer)

    def submit_answer(self, answer: str) -> None:
        """Ghi câu trả lời vào phiên hiện tại, chờ học viên bấm Tiếp tục sau khi trả lời đúng."""
        if self.question is not None:
            self.answer = answer.strip()
            self.confirmed = False

    def note_change(self) -> None:
        """Người làm vừa sửa trang tính: từ đây mới hiện phản hồi theo lỗi (đầu bước mọi ô còn trống)."""
        self.changes_in_step += 1
        self.idle.activity(self.clock())

    def note_printed(self, job: PrintJob | None = None) -> None:
        """Vừa in: in lại thì lần sau thay lần trước (in sai khoảng trang rồi in lại cho đúng)."""
        self.printed_to_pdf, self.print_job = True, job
        self.changes_in_step += 1  # in sai khoảng trang thì nhắc ngay
        self.idle.activity(self.clock())

    @property
    def watched_dialogs(self) -> tuple[str, ...]:
        """Hộp thoại bước hiện tại yêu cầu mở."""
        step = self.current_step
        checks = step["checks"] if step else ()
        return tuple(dict.fromkeys(c["dialog"] for c in checks if c["type"] == dialog_opened.TYPE))

    @property
    def watches_printing(self) -> bool:
        step = self.current_step
        return step is not None and any(c["type"] == printed_to_pdf.TYPE for c in step["checks"])

    def note_dialog(self, epoch: int, dialog: str) -> bool:
        """Ghi nhận hộp thoại đang mở; bỏ tín hiệu còn trong hàng đợi từ bước trước."""
        if epoch != self.selection_epoch or dialog in self.opened_dialogs:
            return False
        if dialog not in self.watched_dialogs:
            return False
        self.opened_dialogs.add(dialog)
        self.idle.activity(self.clock())
        return True

    @property
    def selection_sheets(self) -> tuple[str, ...]:
        """Chỉ quan sát trang tính có điều kiện chọn vùng ở bước hiện tại."""
        step = self.current_step
        return tuple(
            dict.fromkeys(
                check.get("sheet") or self.sheet
                for check in (step["checks"] if step else ())
                if check["type"] == range_selected.TYPE
            )
        )

    def note_selection(self, epoch: int, sheet: str, address: str) -> bool:
        """Ghi nhận vùng chọn đúng; bỏ tín hiệu còn trong hàng đợi từ bước trước."""
        step = self.current_step
        if epoch != self.selection_epoch or step is None:
            return False
        if not any(
            check["type"] == range_selected.TYPE and range_selected.matches(check, sheet, address, self.sheet)
            for check in step["checks"]
        ):
            return False
        selection = (sheet, str(parse_range(address)))
        if selection in self.selected_ranges:
            return False
        self.selected_ranges.add(selection)
        self.idle.activity(self.clock())
        return True

    def confirm(self) -> None:
        """Xác nhận đã quan sát hoặc tiếp tục sau câu trả lời đúng."""
        if self.ready_to_confirm or self.answer_correct:
            self.confirmed = True

    def evaluate(self, current: WorkbookSnapshot) -> Evaluation:
        if self.chain is not None:
            self.chain.reach(self.guide_start)  # cờ giữa luồng đã đạt (cả cờ kiểm giá trị của đoạn gõ)
            self.chain.advance_work(lambda item: self._chain_work_done(item, current))
        ctx = CheckContext(
            current=current,
            default_sheet=self.sheet,
            starter=self.starter,
            solution=self.solution,
            printed_to_pdf=self.printed_to_pdf,
            print_job=self.print_job,
            opened_dialogs=frozenset(self.opened_dialogs),
            learner_confirmed=self.confirmed,
            learner_answer=self.answer,
            selected_ranges=frozenset(self.selected_ranges),
            guide_progress=self.chain.progress if self.chain is not None else None,
        )
        global_states = tuple(
            CheckState(i, c, run_check(c, ctx)) for i, c in enumerate(self.script.get("global_checks", []))
        )
        violations = tuple(s for s in global_states if s.status == CheckStatus.FAILED)
        broken = self._broken_step(ctx)
        self._guard_turn += GUARD_BATCH
        if broken is not None:
            # Kết quả của một bước đã xong vừa bị phá: quay lại bước đó để dẫn làm lại
            index = self.index
            self.done.discard(self.steps[broken]["id"])
            self.go_to(broken)
            return Evaluation(
                index,
                (),
                CheckStatus.FAILED,
                violations,
                None,
                False,
                False,
                rewound_to=broken,
                regressed=True,
            )
        step = self.current_step
        if step is None:
            return Evaluation(self.index, (), CheckStatus.PASSED, violations, None, False, True)
        states = tuple(CheckState(i, c, run_check(c, ctx)) for i, c in enumerate(step["checks"]))
        formats = [state for state in states if state.check["type"] == "number_format"]
        self._number_format_ready = bool(formats) and all(state.result.passed for state in formats)
        self.ready_to_confirm = self.confirmation is not None and all(
            state.result.passed for state in states if state.check["type"] != CONFIRMATION_CHECK
        )
        if self.confirmation is not None and not self.ready_to_confirm:
            self.confirmed = False
        status = _status(states)
        index = self.index
        if status == CheckStatus.PASSED and self._procedural(step):
            # Điều kiện của bước đạt nhưng bố cục lệch cả trước lẫn sau bước (hiện thừa cột, chèn thêm chỗ
            # khác): chưa tính đạt, báo đúng chỗ lệch để học viên hoàn tác (PH-22)
            before, after = self.states[step["id"]]
            off = tuple(deviation(before, after, current, self.current_sheet))
            if off:
                return Evaluation(index, states, CheckStatus.FAILED, violations, None, False, False, off)
        feedback = self._feedback(step, states) if status == CheckStatus.FAILED else None
        evidence = self._evidence(current)
        if self._baseline is None:
            self._baseline = evidence
        acted = self.changes_in_step > 0 or evidence != self._baseline
        self.guide_start, gate = self._gates(step, states, violations, feedback, acted, evidence)
        if self.chain is not None:
            self.chain.reach(self.guide_start)  # lần bấm kế tiếp tính từ đoạn sau cờ vừa đạt
        self.gate = gate if gate is not None and gate.state != GateState.PASSED else None
        if gate is not None and gate.state == GateState.PASSED:
            # Cổng kiểm soát luồng: đủ bằng chứng thì kết thúc bước ngay, không dẫn tiếp hay chờ Đã xong
            self.done.add(step["id"])
            self.go_to(self._next_index(index))
            return Evaluation(
                index, states, CheckStatus.PASSED, violations, None, True, self.finished, gate=gate
            )
        advanced = status == CheckStatus.PASSED and (self.question is None or self.confirmed)
        if advanced and violations and self._next_index(index) >= len(self.steps):
            advanced = False  # dữ liệu gốc còn bị hỏng: chưa báo hoàn thành bài, chờ học viên sửa lại
        if advanced:
            self.done.add(step["id"])
            self.go_to(self._next_index(index))
            return Evaluation(index, states, status, violations, feedback, advanced, self.finished)
        if not self._procedural(step):
            return Evaluation(index, states, status, violations, feedback, advanced, self.finished, gate=gate)
        before, after = self.states[step["id"]]
        if all(not structure_changes(before, current, sheet) for sheet in self.layout_boxes):
            return Evaluation(index, states, status, violations, feedback, advanced, self.finished)
        target = self._rewind_target(current, ctx)
        if target is not None:
            for later in self.steps[target:]:
                self.done.discard(later["id"])
            self.go_to(target)
            return Evaluation(index, states, status, violations, None, False, False, rewound_to=target)
        off = tuple(deviation(before, after, current, self.current_sheet))
        return Evaluation(index, states, status, violations, None if off else feedback, False, False, off)

    def _next_index(self, index: int) -> int:
        """Bước kế tiếp chưa xong sau `index` (sửa xong bước bị phá thì về lại chỗ đang làm dở)."""
        return next(
            (i for i in range(index + 1, len(self.steps)) if self.steps[i]["id"] not in self.done),
            len(self.steps),
        )

    def _guarded_checks(self) -> list[tuple[int, Mapping[str, Any]]]:
        """Điều kiện của các bước đã xong (trước chỗ đang làm) cần giữ đạt: chấm lại được trên file và không
        bước sau nào đổi tiếp cùng vùng. Kịch bản quy trình có cách quay lui riêng (theo trạng thái mong đợi)
        nên không canh ở đây: chèn/xóa dòng ở bước sau làm điều kiện bước trước lệch địa chỉ."""
        if is_procedure(self.script):
            return []
        guarded = []
        for index in range(min(self.index, len(self.steps))):
            step = self.steps[index]
            if step["id"] not in self.done:
                continue
            later = [check for other in self.steps[index + 1 :] for check in other["checks"]]
            guarded += [
                (index, check)
                for check in step["checks"]
                if check["type"] not in SESSION_CHECKS and not self._changed_later(check, later)
            ]
        return guarded

    def _guard_window(self) -> list[tuple[int, Mapping[str, Any]]]:
        """Phần điều kiện bước đã xong được đọc lượt này: tối đa GUARD_BATCH điều kiện, xoay vòng qua các lượt
        để thời gian đọc không tăng theo số bước đã làm; bước cũ bị phá vẫn được phát hiện sau vài lượt."""
        guarded = self._guarded_checks()
        if len(guarded) <= GUARD_BATCH:
            return guarded
        start = self._guard_turn % len(guarded)
        return [*guarded, *guarded][start : start + GUARD_BATCH]

    @property
    def guard_rotates(self) -> bool:
        """Còn điều kiện bước đã xong chưa đọc ở lượt này: cửa sổ đặt lại yêu cầu đọc sau mỗi lượt chấm."""
        return len(self._guarded_checks()) > GUARD_BATCH

    def _changed_later(self, check: Mapping[str, Any], later: Sequence[Mapping[str, Any]]) -> bool:
        """Bước sau có điều kiện trên cùng vùng (cùng trang tính): vùng đó còn được đổi tiếp theo bài."""
        sheet = check.get("sheet") or self.sheet
        mine = _box(check)
        for other in later:
            if "defined_name" in (check["type"], other["type"]):
                # Tên vùng còn được sửa, xóa khi bước sau nhắc lại đúng tên đó, không xét theo vùng ô
                if str(check.get("name")).casefold() == str(other.get("name")).casefold():
                    return True
                continue
            if other["type"] in SESSION_CHECKS or (other.get("sheet") or self.sheet) != sheet:
                continue
            theirs = _box(other)
            if mine is None or theirs is None:
                # Không rõ vùng: chỉ coi là đổi tiếp khi cùng loại điều kiện trên cùng trang tính
                if mine is None and other["type"] == check["type"]:
                    return True
                continue
            if mine.intersects(theirs):
                return True
        return False

    def _broken_step(self, ctx: CheckContext) -> int | None:
        """Bước đã xong sớm nhất mà điều kiện được canh nay KHÔNG đạt (chưa đọc được thì không tính)."""
        for index, check in self._guarded_checks():
            if run_check(check, ctx).status == CheckStatus.FAILED:
                return index
        return None

    def _evidence(self, current: WorkbookSnapshot) -> dict[str, Any]:
        """Trạng thái bài làm dùng làm bằng chứng đã thao tác: mọi thứ học viên có thể đổi trên trang tính
        (giá trị, định dạng, gộp ô, ẩn/hiện, kích thước, bộ lọc, trang in, biểu đồ) và trong phiên (vùng đã
        chọn, đã in PDF, câu trả lời). Excel không báo sự kiện sửa ô khi chỉ gộp ô hay đổi định dạng, nên
        không dựa riêng vào changes_in_step; chỉ so giá trị ô thì gộp ô không bao giờ được tính là đã làm.
        """
        sheets = {
            name: (
                sheet.cells,
                sheet.merged,
                sheet.hidden_rows,
                sheet.hidden_cols,
                sheet.row_heights,
                sheet.col_widths,
                sheet.autofilter,
                sheet.page_setup,
                sheet.charts,
                sheet.frozen,
                sheet.tables,
                sheet.pivots,
            )
            for name, sheet in current.sheets.items()
        }
        return {
            "sheets": sheets,
            "names": current.names,
            "selected": frozenset(self.selected_ranges),
            "chain": self.chain.progress if self.chain is not None else None,
            "printed": (self.printed_to_pdf, self.print_job),
            "dialogs": frozenset(self.opened_dialogs),
            "answer": self.answer,
        }

    def _gates(
        self,
        step: Mapping[str, Any],
        states: Sequence[CheckState],
        violations: Sequence[CheckState],
        feedback: Mapping[str, Any] | None,
        acted: bool,
        evidence: dict[str, Any] | None = None,
    ) -> tuple[int, Gate | None]:
        """Các Red Flag của bước, theo thứ tự trong luồng.

        Trả về (số thao tác đầu không cần dẫn lại, cổng cuối luồng). Cờ giữa đạt thì bỏ các thao tác trước cờ.
        Cờ cuối luồng chỉ được chấm khi học viên đã tới đoạn cuối (mọi cờ giữa đã đạt): đang làm dở đoạn đầu
        thì không báo sai ở đoạn cuối. Bước chỉ hoàn thành khi MỌI cờ cuối đều đạt. Cờ cuối chỉ báo FAIL khi
        học viên đã thao tác trong đoạn cuối. Chưa có thao tác nào trong bước thì không cờ nào được tính (file
        đề đạt sẵn không phải bằng chứng).
        """
        checkpoints = step.get("checkpoints", [])
        if not checkpoints or not acted:
            return 0, None
        total = len(parse_guide(step))
        start = 0
        reached_end = True
        ends: list[Gate] = []
        for checkpoint in checkpoints:
            gate = self._gate(checkpoint, states, violations, feedback)
            if checkpoint["after"] >= total:
                ends.append(gate)
            elif gate.state == GateState.PASSED and (reached_end or self.chain is None):
                start = max(start, checkpoint["after"])
            else:
                # Bước làm theo chuỗi thao tác: cờ phải đạt theo thứ tự (gõ chữ vào B6 trước khi kẻ viền bảng
                # không được bỏ qua đoạn kẻ viền, gộp ô ở trước)
                reached_end = False
        if not ends or not reached_end:
            return start, None
        blocking = next((gate for gate in ends if gate.state != GateState.PASSED), None)
        if blocking is None:
            return start, ends[-1]
        if blocking.state == GateState.FAILED and not self._acted_in_segment(start, evidence):
            return start, None  # vừa tới đoạn cuối, chưa làm gì ở đoạn này: dẫn tiếp, chưa báo sai
        return start, blocking

    def _acted_in_segment(self, start: int, evidence: dict[str, Any] | None) -> bool:
        """Học viên đã đổi bài làm kể từ lúc tới đoạn bắt đầu ở thao tác `start` (đoạn đầu: cả bước)."""
        if start == 0 or evidence is None:
            return True
        if self._segment is None or self._segment[0] != start:
            self._segment = (start, evidence)
            return False
        return evidence != self._segment[1]

    def _gate(
        self,
        checkpoint: Mapping[str, Any],
        states: Sequence[CheckState],
        violations: Sequence[CheckState],
        feedback: Mapping[str, Any] | None,
    ) -> Gate:
        """Một Red Flag: chỉ PASS khi mọi điều kiện được trỏ tới chấm được và đạt, không vi phạm toàn bài."""
        by_id = {state.check.get("id"): state for state in states}
        gated = [by_id[check_id] for check_id in checkpoint["checks"] if check_id in by_id]
        if len(gated) != len(checkpoint["checks"]):
            return Gate(GateState.UNVERIFIED, GATE_UNVERIFIED_MESSAGE)
        failed = [state for state in gated if state.status == CheckStatus.FAILED]
        if failed:
            flagged = tuple(
                Highlight("Sửa ô này", cell, state.check.get("sheet") or self.sheet, role="flag")
                for state in failed
                for cell in (
                    state.result.cells or ((state.check["range"],) if "range" in state.check else ())
                )
            )[:FLAG_CELL_LIMIT]
            message = checkpoint.get("fail_message") or (feedback or {}).get("message") or GATE_FAILED_MESSAGE
            return Gate(GateState.FAILED, message, flagged)
        if any(state.status != CheckStatus.PASSED for state in gated):
            return Gate(GateState.UNVERIFIED, GATE_UNVERIFIED_MESSAGE)
        if violations:
            return Gate(GateState.UNVERIFIED, GATE_VIOLATION_MESSAGE)
        return Gate(GateState.PASSED, checkpoint["pass_message"])

    def _rewind_target(self, current: WorkbookSnapshot, ctx: CheckContext) -> int | None:
        """Bước quy trình trước bước hiện tại mà bài làm khớp trạng thái lúc bắt đầu bước đó (đã hoàn tác).

        Không so độ rộng (COM lệch theo màn hình) nên "đã ẩn H" và "đã ẩn H, đã chỉnh độ rộng" giống nhau: chỉ
        nhận khi điều kiện của bước ngay trước bước đó vẫn đạt trên bài làm (như chấm thử, grade.py).
        """
        for target in range(self.index - 1, -1, -1):
            step = self.steps[target]
            if not self._procedural(step):
                continue
            before = self.states[step["id"]][0]
            if any(structure_changes(before, current, sheet) for sheet in self.layout_boxes):
                continue
            previous = self.steps[target - 1] if target > 0 else None
            if previous is None or all(run_check(c, ctx).passed for c in previous["checks"]):
                return target
        return None

    def _feedback(self, step: Mapping[str, Any], states: Sequence[CheckState]) -> Mapping[str, Any] | None:
        if self.changes_in_step == 0:
            return None
        by_code = {f["code"]: f for f in step.get("feedback", [])}
        failed = [state.result.code for state in states if state.status == CheckStatus.FAILED]
        urgent = immediate_code(StepSignals.of(step), failed)
        if urgent is not None:
            # R1: lỗi phá dữ liệu (ví dụ gõ đè công thức) báo ngay, kể cả khi giảng viên chưa viết phản hồi
            description = code_descriptions().get(urgent, urgent)
            fallback = {"code": urgent, "message": f"{description}. Bấm Ctrl+Z để hoàn tác nếu vừa làm nhầm."}
            return {**by_code.get(urgent, fallback), "immediate": True}
        for state in states:
            code = state.result.code
            if state.status == CheckStatus.FAILED and code in by_code:
                return by_code[code]
        return None

    # ------------------------------------------------------------ gợi ý
    def next_hint(self) -> Mapping[str, Any] | None:
        """Xin thêm một cấp gợi ý (như học viên bấm trợ giúp); hết cấp thì giữ cấp 4."""
        if self.finished:
            return None
        self.hint_level = min(MAX_HINT_LEVEL, self.hint_level + 1)
        self.idle.shown(self.clock())
        return self.hint(self.hint_level)

    def tick(self) -> Mapping[str, Any] | None:
        """Gọi định kỳ: dừng đủ lâu thì tự lên một cấp gợi ý (R8) và trả về gợi ý đó, không thì None."""
        if self.finished:
            return None
        now = self.clock()
        level = self.idle.due_level(self.hint_level, now)
        if level is None:
            return None
        self.hint_level = level
        self.idle.shown(now)
        return self.hint(level)

    def _raw_hint(self, level: int) -> Mapping[str, Any] | None:
        step = self.current_step
        if step is None or not 1 <= level <= MAX_HINT_LEVEL:
            return None
        return step["hints"][level - 1]

    def hint(self, level: int) -> Mapping[str, Any] | None:
        """Gợi ý một cấp; mẫu công thức trong lời gợi ý và thao tác hiện theo dấu phân cách của máy."""
        hint = self._raw_hint(level)
        formulas = self._formulas()
        if hint is None or self.list_separator == "," or not formulas:
            return hint
        out = dict(hint)
        out["text"] = localize_text(hint["text"], formulas, self.list_separator)
        if "actions" in hint:
            out["actions"] = [localize_text(a, formulas, self.list_separator) for a in hint["actions"]]
        return out

    @property
    def notices(self) -> list[str]:
        """Thông báo thường của bước đang làm, theo thứ tự trong kịch bản."""
        step = self.current_step
        return [notice["text"] for notice in step.get("notices", [])] if step else []

    def notice_highlights(self) -> list[Highlight]:
        """Vị trí thông báo do giảng viên đặt: Thẻ yêu cầu (không nhãn, để gia sư đứng cạnh) rồi thông báo
        thường (nhãn là câu thông báo rút gọn). Luôn hiện, không phụ thuộc cấp gợi ý."""
        step = self.current_step
        if step is None:
            return []
        found = []
        if anchor := step.get("task_anchor"):
            found.append(Highlight("", anchor["range"], anchor.get("sheet") or self.sheet, role="notice"))
        for notice in step.get("notices", []):
            if anchor := notice.get("anchor"):
                text = notice["text"]
                label = text if len(text) <= NOTICE_LABEL_LIMIT else text[: NOTICE_LABEL_LIMIT - 1] + "…"
                found.append(
                    Highlight(label, anchor["range"], anchor.get("sheet") or self.sheet, role="notice")
                )
        return found

    def highlights(self, show_targets: bool = False) -> list[Highlight]:
        """Vùng khoanh trên Excel: theo gợi ý cấp 3 khi đã xin tới cấp đó; `show_targets` để giảng viên xem
        luôn vùng mục tiêu, vùng nguồn của bước."""
        step = self.current_step
        if step is None:
            return []
        if self.gate is not None and self.gate.flagged:
            return list(self.gate.flagged)
        found = self.notice_highlights()
        # Nhãn của vùng lấy theo vùng mục tiêu cùng địa chỉ; không có thì ghi chung, không in địa chỉ ô
        labels = {(c.get("sheet"), c["range"]): c.get("label") for c in step["targets"]["cells"]}
        hinted = set()
        if self.hint_level >= LOCATION_LEVEL:
            hinted = {
                (i["cells"].get("sheet"), i["cells"]["range"])
                for i in step["hints"][LOCATION_LEVEL - 1].get("highlight", [])
                if "cells" in i
            }
        if show_targets:
            for cell in step["targets"]["cells"]:
                if (cell.get("sheet"), cell["range"]) in hinted:
                    continue  # cùng vùng với khung gợi ý cấp 3: chỉ vẽ một khung
                label = cell.get("label") or "Vùng của bước"
                found.append(
                    Highlight(label, cell["range"], cell.get("sheet") or self.sheet, role=cell["role"])
                )
        if self.hint_level >= LOCATION_LEVEL:
            for item in step["hints"][LOCATION_LEVEL - 1].get("highlight", []):
                if "cells" in item:
                    cells = item["cells"]
                    label = cells.get("label") or labels.get((cells.get("sheet"), cells["range"]))
                    role = "source" if cells.get("role") == "source" else "hint"  # nguồn: xanh lá, nét đứt
                    found.append(
                        Highlight(
                            label or "Vùng được khoanh",
                            cells["range"],
                            cells.get("sheet") or self.sheet,
                            role=role,
                        )
                    )
                elif "ui" in item:
                    ui = item["ui"]
                    found.append(
                        Highlight(
                            ui.get("label") or ui["control"],
                            control=ui["control"],
                            tab=ui.get("tab"),
                            role="hint",
                        )
                    )
        return found
