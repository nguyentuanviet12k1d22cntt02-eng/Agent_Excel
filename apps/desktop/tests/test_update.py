"""Kiểm tra cập nhật (T7.10): đọc latest.json, so phiên bản, tải và kiểm SHA-256, chạy trình cài đặt."""

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import httpx
import pytest

from tutor_desktop.update import (
    UpdateError,
    UpdateInfo,
    download_installer,
    fetch_update_info,
    launch_installer,
    manifest_url,
    parse_version,
    update_check_enabled,
)
from tutor_desktop.update.installer import INSTALLER_ARGS, DownloadCancelledError
from tutor_desktop.update.manifest import DEFAULT_MANIFEST_URL, MANIFEST_URL_ENV, parse_manifest

INSTALLER_BYTES = b"MZ" + bytes(range(256)) * 4000  # ~1 MB, đủ nhiều khối để thử tiến trình và hủy
INSTALLER_URL = "https://github.com/nhom/repo/releases/download/v0.2.0/GiaSuExcel-Setup-0.2.0.exe"
MANIFEST_URL = "https://github.com/nhom/repo/releases/latest/download/latest.json"


def _manifest(**changes: Any) -> dict[str, Any]:
    data = {
        "version": "0.2.0",
        "minimum_version": "0.1.0",
        "installer_url": INSTALLER_URL,
        "sha256": hashlib.sha256(INSTALLER_BYTES).hexdigest(),
        "notes": "- Thêm tự cập nhật",
    }
    data.update(changes)
    return data


def _info(**changes: Any) -> UpdateInfo:
    return parse_manifest(_manifest(**changes))


def _serve(routes: dict[str, httpx.Response]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        return routes.get(str(request.url), httpx.Response(404))

    return httpx.MockTransport(handler)


# ------------------------------------------------------------ phiên bản


@pytest.mark.parametrize(
    ("text", "expected"), [("0.2.0", (0, 2, 0)), ("v1.10.3", (1, 10, 3)), (" 2.0.0\n", (2, 0, 0))]
)
def test_parse_version_accepts_plain_and_tag_form(text: str, expected: tuple[int, int, int]) -> None:
    assert parse_version(text) == expected


@pytest.mark.parametrize("text", ["", "1.2", "1.2.3.4", "1.2.x", "1.2.3-beta"])
def test_parse_version_rejects_malformed(text: str) -> None:
    with pytest.raises(UpdateError):
        parse_version(text)


def test_version_compares_numerically_not_as_text() -> None:
    info = _info(version="0.10.0")

    assert info.is_newer_than("0.9.0")
    assert not info.is_newer_than("0.10.0")
    assert not info.is_newer_than("1.0.0")


def test_update_is_required_only_below_minimum_version() -> None:
    info = _info(version="0.5.0", minimum_version="0.3.0")

    assert info.is_required_for("0.2.9")
    assert not info.is_required_for("0.3.0")
    assert not info.is_required_for("0.4.1")


# ------------------------------------------------------------ latest.json


def test_parse_manifest_lowercases_sha256_and_keeps_notes() -> None:
    info = _info(sha256=hashlib.sha256(INSTALLER_BYTES).hexdigest().upper())

    assert info.sha256 == hashlib.sha256(INSTALLER_BYTES).hexdigest()
    assert info.notes == "- Thêm tự cập nhật"


@pytest.mark.parametrize(
    "changes",
    [
        {"version": None},
        {"sha256": ""},
        {"installer_url": "http://github.com/nhom/repo/Setup.exe"},
        {"sha256": "abc"},
        {"minimum_version": "mới nhất"},
    ],
)
def test_parse_manifest_rejects_invalid_fields(changes: dict[str, Any]) -> None:
    with pytest.raises(UpdateError):
        parse_manifest(_manifest(**changes))


def test_parse_manifest_rejects_non_object() -> None:
    with pytest.raises(UpdateError):
        parse_manifest(["0.2.0"])


def test_fetch_update_info_reads_latest_json() -> None:
    transport = _serve({MANIFEST_URL: httpx.Response(200, json=_manifest())})

    info = fetch_update_info(MANIFEST_URL, transport=transport)

    assert info.version == "0.2.0"
    assert info.installer_url == INSTALLER_URL


@pytest.mark.parametrize(
    "response",
    [httpx.Response(404), httpx.Response(500), httpx.Response(200, text="<html>không phải JSON</html>")],
)
def test_fetch_update_info_reports_server_problems_as_update_error(response: httpx.Response) -> None:
    with pytest.raises(UpdateError):
        fetch_update_info(MANIFEST_URL, transport=_serve({MANIFEST_URL: response}))


def test_fetch_update_info_reports_network_failure_as_update_error() -> None:
    def offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("mất mạng", request=request)

    with pytest.raises(UpdateError, match="Không kết nối"):
        fetch_update_info(MANIFEST_URL, transport=httpx.MockTransport(offline))


def test_manifest_url_can_be_overridden_by_environment() -> None:
    assert manifest_url({}) == DEFAULT_MANIFEST_URL
    assert manifest_url({MANIFEST_URL_ENV: "http://127.0.0.1:9000/latest.json"}).startswith("http://127")


def test_update_check_runs_only_when_packaged_or_overridden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr("sys.frozen", raising=False)
    assert not update_check_enabled({})
    assert update_check_enabled({MANIFEST_URL_ENV: "http://127.0.0.1:9000/latest.json"})

    monkeypatch.setattr("sys.frozen", True, raising=False)
    assert update_check_enabled({})


# ------------------------------------------------------------ tải file cài đặt


def test_download_installer_writes_file_and_reports_progress(tmp_path: Path) -> None:
    transport = _serve({INSTALLER_URL: httpx.Response(200, content=INSTALLER_BYTES)})
    progress: list[tuple[int, int]] = []

    path = download_installer(
        _info(), tmp_path, on_progress=lambda done, total: progress.append((done, total)), transport=transport
    )

    assert path == tmp_path / "GiaSuExcel-Setup-0.2.0.exe"
    assert path.read_bytes() == INSTALLER_BYTES
    assert progress[-1] == (len(INSTALLER_BYTES), len(INSTALLER_BYTES))
    assert not list(tmp_path.glob("*.part"))


def test_download_installer_deletes_file_when_sha256_mismatches(tmp_path: Path) -> None:
    transport = _serve({INSTALLER_URL: httpx.Response(200, content=INSTALLER_BYTES[:-1] + b"X")})

    with pytest.raises(UpdateError, match="SHA-256"):
        download_installer(_info(), tmp_path, transport=transport)

    assert list(tmp_path.iterdir()) == []


def test_download_installer_stops_and_cleans_up_when_cancelled(tmp_path: Path) -> None:
    transport = _serve({INSTALLER_URL: httpx.Response(200, content=INSTALLER_BYTES)})
    chunks = iter([False, True])

    with pytest.raises(DownloadCancelledError):
        download_installer(_info(), tmp_path, cancelled=lambda: next(chunks, True), transport=transport)

    assert list(tmp_path.iterdir()) == []


def test_download_installer_reports_http_error(tmp_path: Path) -> None:
    with pytest.raises(UpdateError, match="404"):
        download_installer(_info(), tmp_path, transport=_serve({}))

    assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------ chạy trình cài đặt


def test_launch_installer_runs_inno_setup_silently_and_detached(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[tuple[list[str], dict[str, Any]]] = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kwargs: calls.append((args, kwargs)))
    installer = tmp_path / "GiaSuExcel-Setup-0.2.0.exe"

    launch_installer(installer)

    args, kwargs = calls[0]
    assert args == [str(installer), *INSTALLER_ARGS]
    assert "/SILENT" in args
    assert kwargs["creationflags"] & subprocess.DETACHED_PROCESS


def test_launch_installer_reports_missing_file(tmp_path: Path) -> None:
    with pytest.raises(UpdateError, match="trình cài đặt"):
        launch_installer(tmp_path / "khong-co.exe")


def test_manifest_example_in_packaging_matches_parser() -> None:
    # make_manifest.py sinh đúng dạng mà Desktop đọc được
    from importlib.util import module_from_spec, spec_from_file_location

    script = Path(__file__).resolve().parents[1] / "packaging" / "make_manifest.py"
    spec = spec_from_file_location("make_manifest", script)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)

    data = module.build_manifest(
        version="0.2.0",
        minimum_version="0.1.0",
        installer_url=INSTALLER_URL,
        sha256=hashlib.sha256(INSTALLER_BYTES).hexdigest(),
        notes="Ghi chú",
    )

    assert parse_manifest(json.loads(json.dumps(data))).version == "0.2.0"
