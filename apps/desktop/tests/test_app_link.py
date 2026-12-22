"""Link giasuexcel:// từ trang quản trị mở app đã cài: ghi thao tác, chạy thử."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from tutor_desktop.app_link import AppLink, AppLinkError, parse_app_link  # noqa: E402
from tutor_desktop.ui.dialogs import PickerDialog  # noqa: E402

EXERCISE_ID = "7514898e-5ae2-4555-b677-42fcf92fb85e"


@pytest.mark.parametrize(
    "text",
    [
        f"giasuexcel://record/{EXERCISE_ID}",
        f"giasuexcel://record/{EXERCISE_ID}/",  # trình duyệt hay thêm "/" cuối
        f"GiaSuExcel://Record/{EXERCISE_ID.upper()}",
        f"giasuexcel:record/{EXERCISE_ID}",
    ],
)
def test_record_link(text: str) -> None:
    assert parse_app_link(text) == AppLink("record", EXERCISE_ID)


def test_preview_link() -> None:
    assert parse_app_link(f"giasuexcel://preview/{EXERCISE_ID}") == AppLink("preview", EXERCISE_ID)


@pytest.mark.parametrize(
    "text",
    [
        f"https://record/{EXERCISE_ID}",
        f"giasuexcel://delete/{EXERCISE_ID}",
        "giasuexcel://record/khong-phai-uuid",
        f"giasuexcel://record/{EXERCISE_ID}/thua",
        "giasuexcel://record",
    ],
)
def test_bad_links_are_refused(text: str) -> None:
    with pytest.raises(AppLinkError):
        parse_app_link(text)


class FakeClient:
    def exercises(self) -> list[dict]:
        return [{"id": EXERCISE_ID, "title": "Hàm SUM", "code": "b22"}]

    def script_versions(self, exercise_id: str) -> list[dict]:
        return []  # bài mới, chưa có kịch bản: vẫn ghi thao tác được


@pytest.fixture
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


def test_picker_offers_recording_for_exercise_without_script(app: QApplication) -> None:
    picker = PickerDialog(FakeClient())  # type: ignore[arg-type]
    assert "Ghi thao tác" in picker.error.text()
    assert picker.record_button is not None
    picker.record_button.click()
    assert picker.record_exercise_id == EXERCISE_ID
    assert picker.version is None
