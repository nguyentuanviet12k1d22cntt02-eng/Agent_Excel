"""Việc mở file Excel phải chạy lần lượt (máy chủ 512 MB không chịu nổi vài lượt cùng lúc)."""

import threading
import time

import pytest

from tutor_backend.services import workbook_job as module
from tutor_backend.services.workbook_job import workbook_job


def test_jobs_run_one_at_a_time() -> None:
    running, most = 0, 0

    @workbook_job
    def job() -> None:
        nonlocal running, most
        running += 1
        most = max(most, running)
        time.sleep(0.02)
        running -= 1

    threads = [threading.Thread(target=job) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)
    assert most == 1


def test_nested_job_releases_memory_once(monkeypatch: pytest.MonkeyPatch) -> None:
    released: list[bool] = []
    monkeypatch.setattr(module, "_release_memory", lambda: released.append(True))
    inner = workbook_job(lambda: 1)
    assert workbook_job(lambda: inner() + 1)() == 2
    assert released == [True]


def test_failed_job_does_not_block_the_next(monkeypatch: pytest.MonkeyPatch) -> None:
    released: list[bool] = []
    monkeypatch.setattr(module, "_release_memory", lambda: released.append(True))

    @workbook_job
    def broken() -> None:
        raise ValueError("file hỏng")

    with pytest.raises(ValueError, match="file hỏng"):
        broken()
    assert workbook_job(lambda: 3)() == 3
    assert len(released) == 2
