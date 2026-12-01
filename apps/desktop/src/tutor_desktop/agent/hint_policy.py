"""Tín hiệu của bước theo luật gợi ý (docs/thiet-ke/luat-goi-y.md mục 3, 4), phần dùng khi chạy thử.

Hàm thuần, thời gian truyền vào (`now`, giây) để test bằng đồng hồ giả. Áp dụng:
- R1: mã lỗi thuộc `signals.immediate_codes` → phản hồi ngay, không chờ;
- R3: học viên xin gợi ý → đặt lại đồng hồ dừng;
- R8: dừng ≥ `idle_seconds` (cấp 0) hoặc ≥ IDLE_NEXT (đã có gợi ý) → tự lên một cấp, tối đa `max_auto_level`;
- R11: có thay đổi trên trang tính → đặt lại đồng hồ.
Giãn cách COOLDOWN giữa hai lần gia sư tự lên tiếng. Fading theo kỹ năng (mục 5) để Teaching Agent ở GĐ7.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

IDLE_FIRST = 60  # giây, mặc định khi bước không ghi signals.idle_seconds
IDLE_NEXT = 45  # sau khi đã hiện một gợi ý, dừng thêm bao lâu thì tăng tiếp
MAX_AUTO_LEVEL = 3  # cấp 4 không tự hiện (không làm thay)
COOLDOWN = 20  # khoảng cách tối thiểu giữa hai lần tự lên tiếng


@dataclass(frozen=True)
class StepSignals:
    idle_seconds: int = IDLE_FIRST
    max_auto_level: int = MAX_AUTO_LEVEL
    immediate_codes: frozenset[str] = frozenset()

    @classmethod
    def of(cls, step: Mapping[str, Any] | None) -> StepSignals:
        signals = (step or {}).get("signals", {})
        return cls(
            idle_seconds=signals.get("idle_seconds", IDLE_FIRST),
            max_auto_level=signals.get("max_auto_level", MAX_AUTO_LEVEL),
            immediate_codes=frozenset(signals.get("immediate_codes", ())),
        )


class IdleClock:
    """Đồng hồ dừng của một bước: khi nào gia sư tự đưa gợi ý cấp kế tiếp."""

    def __init__(self, signals: StepSignals, now: float) -> None:
        self.signals = signals
        self.last_activity = now
        self.last_message: float | None = None

    def activity(self, now: float) -> None:
        """Học viên vừa thao tác (R11): đếm lại từ đầu."""
        self.last_activity = now

    def shown(self, now: float) -> None:
        """Gia sư vừa hiện một gợi ý (tự đưa hoặc học viên xin)."""
        self.last_activity = now
        self.last_message = now

    def due_level(self, level: int, now: float) -> int | None:
        """Cấp gợi ý cần tự đưa lúc `now`; None khi chưa đủ thời gian, đã chạm cấp tối đa, đang giãn cách."""
        if level >= self.signals.max_auto_level:
            return None
        wait = self.signals.idle_seconds if level == 0 else IDLE_NEXT
        if now - self.last_activity < wait:
            return None
        if self.last_message is not None and now - self.last_message < COOLDOWN:
            return None
        return level + 1


def immediate_code(signals: StepSignals, failed_codes: Iterable[str | None]) -> str | None:
    """Mã lỗi đầu tiên cần phản hồi ngay (R1)."""
    return next((code for code in failed_codes if code in signals.immediate_codes), None)
