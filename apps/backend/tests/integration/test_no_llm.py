"""Luồng soạn thủ công không gọi LLM (GĐ10 bước 10.3, T8.6): số lần gọi LLM = 0.

AI chỉ có ở một API riêng, khi giảng viên bấm "Viết lời bằng AI" (`POST .../step-suggestions/ai`, T5.5), gọi
qua httpx tới địa chỉ trong `.env`. Luồng thủ công không đi qua đó. Kiểm như sau:

1. Chạy cả luồng soạn qua API thật (tạo bài, gợi ý bước, "Lấy từ đáp án", lưu dở, tự kiểm, chấm thử, rà nhập
   JSON, lưu thành bản, gói chạy thử Desktop) trong khi mọi kết nối mạng ra ngoài máy bị chặn ở mức socket:
   số lần thử kết nối ra ngoài phải bằng 0 và mọi bước vẫn chạy được.
2. Repo không khai báo, không import SDK LLM nào và không ghi địa chỉ API của nhà cung cấp đã dùng.
"""

import re
import socket
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[4]
FIXTURES = ROOT / "packages" / "excel_core" / "tests" / "fixtures" / "authoring" / "cong-thuc"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}
# Thư viện gọi LLM hay gặp (Python và npm) và địa chỉ API của nhà cung cấp đã dùng ở T0.4–T5.8
LLM_PACKAGES = (
    "openai",
    "anthropic",
    "google-generativeai",
    "google-genai",
    "mistralai",
    "cohere",
    "ollama",
    "langchain",
    "litellm",
    "@anthropic-ai/sdk",
    "@google/generative-ai",
)
LLM_MODULES = ("openai", "anthropic", "google.generativeai", "google.genai", "mistralai", "cohere", "ollama")
LLM_ENDPOINT = "inceptionlabs.ai"


@pytest.fixture
def outbound(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Chặn mọi kết nối mạng ra ngoài máy; trả danh sách các lần thử (phải rỗng)."""
    attempts: list[Any] = []
    connect, connect_ex, getaddrinfo = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def outside(address: Any) -> bool:
        return isinstance(address, tuple) and str(address[0]) not in LOCAL_HOSTS

    def guarded_connect(self: socket.socket, address: Any) -> None:
        if outside(address):
            attempts.append(address)
            raise OSError("test chặn kết nối ra ngoài")
        connect(self, address)

    def guarded_connect_ex(self: socket.socket, address: Any) -> int:
        if outside(address):
            attempts.append(address)
            raise OSError("test chặn kết nối ra ngoài")
        return connect_ex(self, address)

    def guarded_getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if host is not None and str(host) not in LOCAL_HOSTS:
            attempts.append(host)
            raise OSError("test chặn tra tên miền")
        return getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
    return attempts


def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.json()
    return response.json()


def test_manual_authoring_flow_runs_with_outbound_network_blocked(
    client: TestClient, make_user, auth, outbound
):
    teacher = auth(make_user("teacher"))
    files = {
        name: (f"{stem}.xlsx", (FIXTURES / f"{stem}.xlsx").read_bytes(), XLSX)
        for name, stem in (
            ("starter_file", "de"),
            ("solution_file", "dap-an"),
        )
    }
    data = {"code": "khong-llm", "title": "Bảng lương", "sheet_name": "Bang_luong"}
    exercise = ok(client.post("/api/v1/exercises", data=data, files=files, headers=teacher), 201)
    base = f"/api/v1/exercises/{exercise['id']}"

    suggestions = ok(client.get(f"{base}/step-suggestions", headers=teacher))
    assert len(suggestions["steps"]) == 3
    # "Lấy từ đáp án" của khối Kiểm chứng: tiêu chí từ chênh lệch trong vùng
    changes = ok(client.get(f"{base}/script-suggestions", params={"range": "E4:E9"}, headers=teacher))
    assert changes["changes"]

    steps = [item["step"] for item in suggestions["steps"]]
    doc = {
        "format": "authoring/1",
        "exercise": {"title": "Bảng lương", "sheet": "Bang_luong"},
        "groups": [{"id": "g1", "sheet": "Bang_luong", "steps": steps}],
    }
    draft = ok(
        client.put(f"{base}/script-draft", json={"content": doc, "expected_token": None}, headers=teacher)
    )
    token = draft["edit_token"]
    report = ok(client.post(f"{base}/script-draft/self-check", json={"edit_token": token}, headers=teacher))
    assert {result["state"] for result in report["results"]} == {"passed"}
    for attempt, passed in (("dung", True), ("sai-go-cung", False)):
        upload = {"file": (f"{attempt}.xlsx", (FIXTURES / f"{attempt}.xlsx").read_bytes(), XLSX)}
        graded = ok(
            client.post(
                f"{base}/script-draft/try-out", data={"edit_token": token}, files=upload, headers=teacher
            )
        )
        assert (graded["report"]["current_step_id"] is None) is passed
    transfer = ok(client.post(f"{base}/authoring-transfer-preview", json={"content": doc}, headers=teacher))
    assert transfer["compiled_ok"] is True

    version = ok(
        client.post(f"{base}/script-draft/finalize", json={"edit_token": token}, headers=teacher), 201
    )
    bundle = ok(client.get(f"/api/v1/scripts/{version['id']}/preview-bundle", headers=teacher))
    assert len(bundle["content"]["steps"]) == 3

    assert outbound == [], f"luồng thủ công thử kết nối ra ngoài: {outbound}"


def _sources(*patterns: str) -> list[Path]:
    skip = {"node_modules", ".venv", "dist", "build", "__pycache__"}
    found = []
    for pattern in patterns:
        found += [p for p in ROOT.glob(pattern) if not skip & set(p.relative_to(ROOT).parts)]
    return found


def test_repo_declares_and_imports_no_llm_library():
    manifests = [
        ROOT / "requirements-dev.txt",
        *(ROOT / part / "pyproject.toml" for part in ("apps/backend", "apps/desktop", "packages/excel_core")),
        ROOT / "apps" / "web" / "package.json",
    ]
    problems = []
    for manifest in manifests:
        text = manifest.read_text(encoding="utf-8")
        for package in LLM_PACKAGES:
            if re.search(rf"""["'\s]{re.escape(package)}["'\s=<>~\[]""", text):
                problems.append(f"{manifest.relative_to(ROOT)}: khai báo {package}")
    python = re.compile(rf"^\s*(?:import|from)\s+({'|'.join(map(re.escape, LLM_MODULES))})\b", re.MULTILINE)
    code = _sources(
        "apps/*/src/**/*.py", "packages/*/src/**/*.py", "apps/web/src/**/*.ts", "apps/web/src/**/*.tsx"
    )
    assert len(code) > 50, "không thấy mã nguồn: đường dẫn quét đã sai?"
    for path in code:
        text = path.read_text(encoding="utf-8")
        if python.search(text) or LLM_ENDPOINT in text or re.search(r"""from\s+["']openai["']""", text):
            problems.append(f"{path.relative_to(ROOT)}: dùng thư viện hoặc API LLM")
    assert not problems, "\n".join(problems)
