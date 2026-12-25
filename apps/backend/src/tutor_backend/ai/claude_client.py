"""Gọi Claude qua API riêng của Anthropic (`POST /v1/messages`), dùng httpx như `llm_client`.

Không đi qua lớp tương thích OpenAI: lớp đó bỏ qua mức suy luận và hãng khuyên không dùng lâu dài.
Không dùng SDK: repo không khai báo SDK của nhà cung cấp nào, và máy chủ chỉ có 512 MB bộ nhớ.
"""

from typing import Any
from urllib.parse import urlsplit

import httpx

from tutor_backend.ai.llm_client import (
    TRUNCATED,
    LLMError,
    LLMOutputError,
    LLMTruncatedError,
    OpenAICompatibleClient,
)

CLAUDE_HOST = "api.anthropic.com"
API_VERSION = "2026-10-21"


def is_claude(base_url: str) -> bool:
    return urlsplit(base_url.strip()).hostname == CLAUDE_HOST


class ClaudeClient(OpenAICompatibleClient):
    """Cùng cách dùng với `OpenAICompatibleClient`; địa chỉ có hay không có `/v1` ở cuối đều được."""

    PATH = "/v1/messages"

    def __init__(self, *, base_url: str, **options: Any) -> None:
        super().__init__(base_url=base_url.rstrip("/").removesuffix("/v1"), **options)

    def _headers(self, api_key: str) -> dict[str, str]:
        return {"x-api-key": api_key, "anthropic-version": API_VERSION}

    def _ask(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> httpx.Response:
        output: dict[str, Any] = {"format": {"type": "json_schema", "schema": schema}}
        if self._reasoning_effort:
            output["effort"] = self._reasoning_effort
        return self._post(
            {
                "model": self.model,
                "max_tokens": self._max_tokens,
                "system": system,
                "messages": [{"role": "user", "content": user}],
                "output_config": output,
            }
        )

    def _tokens(self, usage: dict[str, Any]) -> tuple[int, int]:
        return int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0)

    def _answer_text(self, body: dict[str, Any]) -> str:
        reason = body.get("stop_reason")
        if reason == "max_tokens":
            raise LLMTruncatedError(TRUNCATED)
        if reason == "refusal":
            raise LLMError("AI từ chối soạn nội dung này")
        if reason != "end_turn":
            raise LLMOutputError(f"AI dừng giữa chừng ({reason})")
        # Câu trả lời có thể mở đầu bằng khối suy luận: chỉ lấy khối chữ
        blocks = body.get("content") or []
        return "".join(block.get("text", "") for block in blocks if block.get("type") == "text")
