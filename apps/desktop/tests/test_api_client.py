"""Client API của Desktop: đăng nhập, tự làm mới token, lỗi tiếng Việt của Backend."""

import json
from pathlib import Path

import httpx
import pytest

from tutor_desktop.api_client.client import ApiClient, ApiError


class FakeBackend:
    def __init__(self) -> None:
        self.issued = 0
        self.expired = False
        self.requests: list[httpx.Request] = []
        self.draft: dict | None = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.removeprefix("/api/v1")
        if path == "/auth/login":
            body = json.loads(request.content)
            if body["password"] != "matkhau123":
                return httpx.Response(
                    401, json={"code": "invalid_credentials", "message": "Email hoặc mật khẩu không đúng"}
                )
            return self.tokens()
        if path == "/auth/refresh":
            self.expired = False
            return self.tokens()
        if request.headers.get("Authorization") != f"Bearer access-{self.issued}" or self.expired:
            return httpx.Response(401, json={"code": "token_expired", "message": "Token đã hết hạn"})
        if path == "/auth/me":
            return httpx.Response(200, json={"email": "gv@tdmu.edu.vn", "role": "teacher"})
        if path == "/exercises/e1/original-starter-file":
            return httpx.Response(200, content=b"PK-file-de")
        if path == "/scripts/v1/preview-runs" and request.method == "POST":
            return httpx.Response(201, json={"id": "r1", **json.loads(request.content)})
        if path == "/exercises/e1/script-draft" and request.method == "GET":
            assert request.url.params["as_authoring"] == "true"
            return httpx.Response(200, content=json.dumps(self.draft).encode())
        if path == "/exercises/e1/script-draft" and request.method == "PUT":
            body = json.loads(request.content)
            if self.draft is not None and body["expected_token"] != self.draft["edit_token"]:
                return httpx.Response(409, json={"code": "script_draft_conflict", "message": "Bản đã đổi"})
            self.draft = {"edit_token": f"t{self.issued}-{len(self.requests)}", "content": body["content"]}
            return httpx.Response(200, content=json.dumps(self.draft).encode())
        if path == "/desktop/assignments":
            return httpx.Response(200, json=[{"exercise_code": "b22", "title": "Hàm SUM", "revision": 2}])
        if path == "/desktop/exercises/b22/script":
            if request.headers.get("If-None-Match") == '"v2"':
                return httpx.Response(304, headers={"ETag": '"v2"'})
            return httpx.Response(200, json={"version_id": "v2", "mode": "tutor"}, headers={"ETag": '"v2"'})
        if path == "/exercises/e1/starter-file":
            return httpx.Response(200, content=b"PK-de-da-nhung-ma")
        if path == "/scripts/v1/preview-bundle":
            return httpx.Response(200, json={"version_id": "v1", "content": {}, "references": {}})
        return httpx.Response(404, json={"code": "not_found", "message": "Không tìm thấy"})

    def tokens(self) -> httpx.Response:
        self.issued += 1
        return httpx.Response(
            200, json={"access_token": f"access-{self.issued}", "refresh_token": "r", "expires_in": 3600}
        )


def client(backend: FakeBackend) -> ApiClient:
    return ApiClient("http://may-chu:8000", transport=httpx.MockTransport(backend.handler))


def test_login_then_calls_carry_token_and_refresh_once_when_expired(tmp_path: Path):
    backend = FakeBackend()
    api = client(backend)

    assert api.login("gv@tdmu.edu.vn", "matkhau123")["role"] == "teacher"
    backend.expired = True
    bundle = api.preview_bundle("v1")
    saved = api.download_original_starter("e1", tmp_path / "chay-thu" / "de.xlsx")

    assert bundle["version_id"] == "v1"
    assert saved.read_bytes() == b"PK-file-de"
    assert [r.url.path for r in backend.requests].count("/api/v1/auth/refresh") == 1


def test_errors_carry_backend_message():
    api = client(FakeBackend())
    with pytest.raises(ApiError) as wrong:
        api.login("gv@tdmu.edu.vn", "sai")
    assert (wrong.value.code, str(wrong.value)) == ("invalid_credentials", "Email hoặc mật khẩu không đúng")

    api.login("gv@tdmu.edu.vn", "matkhau123")
    with pytest.raises(ApiError) as missing:
        api.get("/khong-co")
    assert missing.value.status == 404


def test_network_error_is_explained():
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    api = ApiClient("http://may-chu:8000", transport=httpx.MockTransport(refuse))
    with pytest.raises(ApiError, match="Không kết nối được máy chủ http://may-chu:8000"):
        api.login("gv@tdmu.edu.vn", "matkhau123")


def test_record_preview_run_posts_the_payload():
    backend = FakeBackend()
    api = client(backend)
    api.login("gv@tdmu.edu.vn", "matkhau123")
    payload = {
        "started_at": "2026-12-02T08:00:00+00:00",
        "finished_at": "2026-12-02T08:10:00+00:00",
        "results": {"finished": True, "steps": [], "global_checks": []},
    }
    saved = api.record_preview_run("v1", payload)
    assert saved["id"] == "r1"
    sent = backend.requests[-1]
    assert (sent.method, sent.url.path) == ("POST", "/api/v1/scripts/v1/preview-runs")
    assert json.loads(sent.content) == payload


def test_script_draft_is_read_as_authoring_and_saved_with_the_token_read():
    backend = FakeBackend()
    api = client(backend)
    api.login("gv@tdmu.edu.vn", "matkhau123")
    assert api.script_draft("e1") is None
    saved = api.save_script_draft("e1", None, {"format": "authoring/1"})
    assert api.script_draft("e1") == saved
    with pytest.raises(ApiError) as error:
        api.save_script_draft("e1", "token-cu", {"format": "authoring/1"})
    assert error.value.status == 409


def test_learner_reads_assignments_and_downloads_the_starter_by_its_full_url(tmp_path: Path):
    api = client(FakeBackend())
    api.login("hv@tdmu.edu.vn", "matkhau123")

    assignments = api.assignments()
    # Backend trả đường dẫn đầy đủ /api/v1/...; client đã có tiền tố nên phải bỏ đi
    starter = api.download("/api/v1/exercises/e1/starter-file", tmp_path / "de" / "b22.xlsx")

    assert assignments[0]["exercise_code"] == "b22"
    assert starter.read_bytes() == b"PK-de-da-nhung-ma"


def test_published_script_returns_etag_and_none_when_unchanged():
    api = client(FakeBackend())
    api.login("hv@tdmu.edu.vn", "matkhau123")

    script, etag = api.published_script("b22")  # type: ignore[misc]
    unchanged = api.published_script("b22", etag)

    assert script["version_id"] == "v2"
    assert etag == '"v2"'
    assert unchanged is None
