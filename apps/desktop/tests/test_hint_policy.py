"""Tín hiệu của bước (GĐ3 bước 3.4, luat-goi-y.md): đồng hồ dừng, cấp tự đưa tối đa, mã báo ngay."""

from tutor_desktop.agent.hint_policy import (
    COOLDOWN,
    IDLE_FIRST,
    IDLE_NEXT,
    MAX_AUTO_LEVEL,
    IdleClock,
    StepSignals,
    immediate_code,
)


def test_step_without_signals_uses_the_defaults_of_the_rules():
    assert StepSignals.of({"id": "s"}) == StepSignals(IDLE_FIRST, MAX_AUTO_LEVEL, frozenset())
    assert StepSignals.of(None).max_auto_level == 3


def test_idle_escalates_one_level_at_a_time_up_to_the_cap():
    clock = IdleClock(StepSignals(idle_seconds=30, max_auto_level=2), now=0)
    assert clock.due_level(0, 29.9) is None
    assert clock.due_level(0, 30) == 1
    clock.shown(30)
    assert clock.due_level(1, 30 + IDLE_NEXT - 1) is None
    assert clock.due_level(1, 30 + IDLE_NEXT) == 2
    clock.shown(30 + IDLE_NEXT)
    assert clock.due_level(2, 10_000) is None  # chạm max_auto_level: cấp sau chỉ khi học viên xin


def test_activity_restarts_the_count():
    clock = IdleClock(StepSignals(idle_seconds=60), now=0)
    clock.activity(50)
    assert clock.due_level(0, 100) is None
    assert clock.due_level(0, 110) == 1


def test_cooldown_after_a_hint_the_learner_asked_for():
    clock = IdleClock(StepSignals(idle_seconds=15), now=0)
    clock.shown(10)  # học viên bấm trợ giúp
    clock.activity(10)
    assert clock.due_level(1, 10 + IDLE_NEXT) == 2
    clock.shown(100)
    clock.last_activity = 0  # dù đã dừng rất lâu, vẫn giãn cách sau lần lên tiếng trước
    assert clock.due_level(2, 100 + COOLDOWN - 1) is None


def test_immediate_code_picks_the_first_failed_code_in_the_list():
    signals = StepSignals(immediate_codes=frozenset({"formula_overwritten"}))
    assert immediate_code(signals, ["wrong_value", "formula_overwritten"]) == "formula_overwritten"
    assert immediate_code(signals, ["wrong_value", None]) is None
