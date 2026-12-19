from datetime import datetime

from excel_core.checks import LIVE_ONLY_TYPES, CheckContext, CheckStatus, read_requests, run_check
from excel_core.snapshot import WorkbookSnapshot

CHECK = {"type": "actions_done", "through": 3}
EMPTY = WorkbookSnapshot("com", datetime(2026, 12, 5), None, ("S",), "S", {})


def _run(progress: int | None):
    return run_check(CHECK, CheckContext(EMPTY, "S", guide_progress=progress))


def test_passes_once_the_chain_reached_the_required_action():
    assert _run(3).status == CheckStatus.PASSED
    assert _run(5).status == CheckStatus.PASSED


def test_fails_while_the_chain_is_incomplete():
    result = _run(2)
    assert (result.status, result.code) == (CheckStatus.FAILED, "actions_incomplete")


def test_only_a_desktop_session_can_tell():
    assert _run(None).status == CheckStatus.NOT_EVALUABLE
    assert CHECK["type"] in LIVE_ONLY_TYPES
    assert read_requests([CHECK], "S") == {}
