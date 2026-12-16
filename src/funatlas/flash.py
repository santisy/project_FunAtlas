"""Small opt-in DeepSeek client. The web adapter requires a private deployment and an explicit request."""

import hashlib
import json
import os
import time
from datetime import UTC, datetime
from typing import Any, Literal, Self

import httpx
from pydantic import BaseModel, Field, model_validator

MODEL = "deepseek-flash"
ENDPOINT = "https://api.deepseek.com/chat/completions"


class FlashHTTPError(RuntimeError):
    """Expose the provider status without logging the request or response body."""

    def __init__(self, status: int) -> None:
        self.status = status
        super().__init__(f"DeepSeek HTTP {status}")


class Usage(BaseModel):
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    prompt_cache_hit_tokens: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def valid_hit_count(self) -> Self:
        if self.prompt_cache_hit_tokens > self.prompt_tokens:
            raise ValueError("Impossible cache accounting")
        return self

    def cost_cny(self, *, peak: bool) -> float:
        """Estimate using the 2026-12-14 tariff. Never presented as an invoice."""
        misses = self.prompt_tokens - self.prompt_cache_hit_tokens
        return (
            (misses + 0.02 * self.prompt_cache_hit_tokens + 4 * self.completion_tokens)
            * (2 if peak else 1)
            / 1_000_000
        )


class Completion(BaseModel):
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    requested_at: datetime
    model: str
    fingerprint: str | None = Field(pattern=r"^[A-Za-z0-9_:.+-]{1,128}$")
    ms: float = Field(ge=0, allow_inf_nan=False)
    finish: str
    usage: Usage
    content: str


def payload(
    system: str,
    user: str,
    *,
    limit: int,
    output: Literal["text", "json_object"] = "text",
    thinking: bool = False,
) -> dict[str, Any]:
    if not 1 <= limit <= 4096 or not 1 <= len(system) + len(user) <= 12_000:
        raise ValueError("Request exceeds study bounds")
    body: dict[str, Any] = {
        "model": MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "thinking": {"type": "disabled"},
        "temperature": 0,
        "max_tokens": limit,
        "stream": False,
    }
    if thinking:
        body.pop("temperature")
        body.update(thinking={"type": "enabled"}, reasoning_effort="high")
    if output == "json_object":
        body["response_format"] = {"type": "json_object"}
    return body


def request_digest(body: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class Flash:
    """No remote tools, retries, redirects, implicit proxy, or storage of provider internals."""

    def __init__(self, *, transport: httpx.BaseTransport | None = None) -> None:
        key = os.getenv("DEEPSEEK_API_KEY")
        if not key or not key.strip():
            raise ValueError("DEEPSEEK_API_KEY is required only for opt-in inference")
        self._http = httpx.Client(
            headers={"Authorization": f"Bearer {key.strip()}"},
            timeout=httpx.Timeout(150, connect=10),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self._http.close()

    def complete(self, body: dict[str, Any]) -> Completion:
        if body.get("model") != MODEL or set(body) - {
            "model",
            "messages",
            "thinking",
            "temperature",
            "max_tokens",
            "stream",
            "response_format",
            "reasoning_effort",
        }:
            raise ValueError("Unexpected model or request fields")
        when = datetime.now(UTC)
        t0 = time.perf_counter()
        try:
            response = self._http.post(ENDPOINT, json=body)
        except httpx.HTTPError as err:
            raise RuntimeError(f"DeepSeek network failure ({type(err).__name__})") from None
        if not response.is_success:
            raise FlashHTTPError(response.status_code)
        data = response.json()
        choice = data["choices"][0]
        return Completion(
            input_sha256=request_digest(body),
            requested_at=when,
            model=data["model"],
            fingerprint=data.get("system_fingerprint"),
            ms=round(1000 * (time.perf_counter() - t0), 3),
            finish=choice["finish_reason"],
            usage=Usage.model_validate(data["usage"]),
            content=choice["message"].get("content") or "",
        )
