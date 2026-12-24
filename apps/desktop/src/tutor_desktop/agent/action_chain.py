"""Theo dõi chuỗi thao tác của bước soạn bằng cách làm mẫu (T6.13, điều kiện `actions_done`).

Bước đạt khi học viên làm đúng các thao tác của `guide` theo thứ tự đã ghi: chọn đúng vùng, bấm đúng nút
Ribbon / mục menu / điều khiển hộp thoại; nhập, sao chép công thức và thêm trang tính xong theo trạng thái
file như khi dẫn. Chuỗi không được gãy:

- đang chờ bấm công cụ mà chọn sang vùng khác, hoặc bấm một lệnh Ribbon khác: về lại lần chọn vùng của đoạn
  đó (vùng đang chọn vẫn đúng thì chỉ cần bấm lại từ công cụ đầu của đoạn);
- bấm lại đúng công cụ vừa bấm (mở lại menu), bấm trong hộp thoại ngoài điều khiển đang chờ, bấm thẻ Ribbon,
  ô: không tính là gãy.

Chỉ là logic: luồng giám sát đưa vào vùng chọn và lần bấm đã nhận ra (như lúc ghi), phiên chạy thử đưa vào
trạng thái file cho thao tác nhập công thức.
"""

import time
from collections.abc import Callable, Iterable, Sequence

from excel_core.authoring.record import Action, ActionKind
from excel_core.ribbon_catalog import same_control
from excel_core.snapshot import same_sheet
from tutor_desktop.agent.guide import ADD_SHEET, DIALOG, UNSUPPORTED, GuideItem, selection_matches

SELECTS = frozenset({"select", "select_cells", "select_sheet"})
WORK = frozenset({"enter_formula", "fill", ADD_SHEET})  # xong theo trạng thái file
AUTO = frozenset({"observe", UNSUPPORTED})  # không theo dõi được: tới là qua
# Lần bấm tới trước sự kiện đổi vùng chọn (hai luồng khác nhau báo về) được giữ chừng này giây
LATE_SELECTION_SECONDS = 1.0
PENDING_CLICKS = 4


class ActionChain:
    def __init__(
        self,
        items: Sequence[GuideItem],
        sheet: str,
        stops: Iterable[int] = (),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """`stops`: vị trí các Red Flag kiểm kết quả trên file (giá trị vừa gõ…), không phải kiểm chuỗi thao
        tác: chuỗi dừng ở đó tới khi cờ đạt (`reach`). Không thì vùng đang chọn sẵn đẩy chuỗi qua luôn đoạn gõ
        (gộp B6:H6 xong, B6:H6 vẫn đang chọn: chưa gõ chữ đã dẫn sang bấm căn lề)."""
        self.items = tuple(items)
        self.sheet = sheet  # trang tính của bước (vùng chọn trên trang khác không khớp)
        self.stops = tuple(sorted(stop for stop in stops if 0 < stop < len(self.items)))
        self.progress = 0  # số thao tác đầu đã làm đúng thứ tự
        self.floor = 0  # thao tác trước chỗ này đã có Red Flag xác nhận: chuỗi gãy không lùi qua đây
        self._selection: tuple[str, str] | None = None
        self._clock = clock
        self._pending: list[tuple[float, Action]] = []  # lần bấm đang chờ sự kiện vùng chọn tới muộn
        self._skip_auto()

    @property
    def complete(self) -> bool:
        return self.progress >= len(self.items)

    @property
    def _limit(self) -> int:
        """Chuỗi chỉ được tiến tới Red Flag kiểm kết quả đầu tiên chưa đạt."""
        return next((stop for stop in self.stops if stop > self.floor), len(self.items))

    def _held(self) -> bool:
        return self.progress >= self._limit

    def reach(self, index: int) -> bool:
        """Red Flag giữa luồng đã đạt sau thao tác `index` (đoạn gõ dữ liệu: học viên bấm một ô rồi gõ, không
        bôi cả vùng; cờ kiểm giá trị đạt là đủ): các thao tác trước đó tính là xong."""
        before = self.progress
        self.floor = max(self.floor, index)
        self.progress = max(self.progress, self.floor)
        self._skip_auto()
        # Sau cờ tới ngay một lần chọn vùng mà vùng đó đang được chọn sẵn (gộp ô xong, vùng chọn vẫn là vùng
        # vừa gộp): Excel không báo đổi vùng chọn nữa nên phải tính luôn, nếu không bước kẹt ở lần chọn cuối.
        self._advance_selects()
        return self.progress != before

    # ------------------------------------------------------------ tín hiệu vào
    def note_selection(self, sheet: str, address: str) -> bool:
        """Vùng chọn vừa đổi. Trả True khi chỗ đang làm của chuỗi thay đổi."""
        self._selection = (sheet, address)
        if self.complete:
            return False
        before = self.progress
        item = self.items[self.progress]
        if item.action in SELECTS:
            self._advance_selects()
        elif item.action == "click":
            start = self._segment_start(self.progress)
            if max(start, self.floor) < self.progress and not self._selected(self.items[start]):
                self.progress = max(start, self.floor)  # chọn sang vùng khác giữa chừng: chọn lại vùng
        # Đang nhập công thức, thao tác trong hộp thoại: đổi vùng chọn là một phần của thao tác
        self._replay_pending()
        return self.progress != before

    def note_click(self, action: Action) -> bool:
        """Lần bấm đã nhận ra (nút Ribbon, mục menu, điều khiển hộp thoại)."""
        if self.complete:
            return False
        before = self.progress
        self._advance_selects()  # vùng đã chọn sẵn từ trước khi tới bước
        if self.complete:
            return self.progress != before
        if self.items[self.progress].action in SELECTS and action.kind in {
            ActionKind.RIBBON,
            ActionKind.DIALOG,
        }:
            # Đang chờ chọn vùng mà đã bấm công cụ: sự kiện vùng chọn (luồng giám sát) có thể tới sau lần bấm
            # (luồng bắt chuột) khi bôi vùng rồi bấm ngay. Giữ lần bấm, vùng chọn đúng tới kịp thì tính lại.
            self._pending = [*self._pending[-(PENDING_CLICKS - 1) :], (self._clock(), action)]
            return self.progress != before
        self._click(action)
        return self.progress != before

    def _replay_pending(self) -> None:
        pending, self._pending = self._pending, []
        now = self._clock()
        for at, action in pending:
            if self.complete or self.items[self.progress].action in SELECTS:
                return
            if now - at <= LATE_SELECTION_SECONDS:
                self._click(action)

    def _click(self, action: Action) -> None:
        item = self.items[self.progress]
        if _matches(item, action) and not self._held():
            self.progress += 1
            self._skip_auto()
        elif self.progress > 0 and _matches(self.items[self.progress - 1], action):
            pass  # bấm lại đúng công cụ vừa bấm (mở lại menu)
        elif action.kind == ActionKind.RIBBON and item.action not in WORK:
            # Bấm lệnh khác giữa chừng: làm lại đoạn này từ lần chọn vùng
            self.progress = max(self._segment_start(self.progress), self.floor)
            self._advance_selects()

    def advance_work(self, done: Callable[[GuideItem], bool]) -> bool:
        """Thao tác nhập, sao chép công thức, thêm trang tính: xong khi trạng thái file cho thấy đã làm."""
        before = self.progress
        while (
            not self.complete
            and not self._held()
            and self.items[self.progress].action in WORK
            and done(self.items[self.progress])
        ):
            self.progress += 1
            self._skip_auto()
            self._advance_selects()
        return self.progress != before

    # ------------------------------------------------------------ nội bộ
    def _selected(self, item: GuideItem) -> bool:
        if self._selection is None:
            return False
        sheet, address = self._selection
        if item.action == "select_sheet":
            return same_sheet(sheet, item.sheet or "")
        return same_sheet(sheet, item.sheet or self.sheet) and selection_matches(item, address)

    def _advance_selects(self) -> None:
        while not self.complete and not self._held() and self.items[self.progress].action in SELECTS:
            if not self._selected(self.items[self.progress]):
                return
            self.progress += 1
            self._skip_auto()

    def _skip_auto(self) -> None:
        while not self.complete and not self._held() and self.items[self.progress].action in AUTO:
            self.progress += 1

    def _segment_start(self, index: int) -> int:
        """Lần chọn vùng mở đầu đoạn chứa thao tác `index` (không có thì đầu chuỗi)."""
        for i in range(min(index, len(self.items) - 1), -1, -1):
            if self.items[i].action in SELECTS:
                return i
        return 0


def _matches(item: GuideItem, action: Action) -> bool:
    if item.action == "click":
        return action.kind == ActionKind.RIBBON and same_control(item.control, action.control)
    if item.action == DIALOG:
        if action.kind != ActionKind.DIALOG or action.dialog != item.dialog:
            return False
        if item.control:
            return action.control == item.control
        return action.control is None and action.tab == item.dialog_tab
    return False
