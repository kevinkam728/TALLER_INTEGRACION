import httpx
from typing import Any
from dataclasses import dataclass

from app.core.config import settings


@dataclass
class LLMMessage:
    role: str  # "system", "user", "assistant"
    content: str


@dataclass
class LLMResponse:
    content: str
    model: str
    usage: dict[str, int] | None = None


class LLMClient:
    """Cliente aislado para consumir APIs de LLM (OpenAI-compatible)."""

    def __init__(self, timeout: float | None = None):
        self.timeout = timeout or settings.llm_timeout_seconds
        self.api_key = settings.llm_api_key
        self.model = settings.llm_model
        self.base_url = settings.llm_base_url.rstrip("/")
        self._client: httpx.AsyncClient | None = None

    @property
    def is_configured(self) -> bool:
        """Check if LLM API key is configured."""
        return self.api_key is not None and len(self.api_key) > 0

    async def __aenter__(self) -> "LLMClient":
        if not self.is_configured:
            raise RuntimeError("LLM API key not configured")
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("LLMClient not initialized. Use async context manager.")
        return self._client

    async def chat_completion(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 1000,
    ) -> LLMResponse:
        """
        Realiza una completion de chat.
        Compatible con APIs OpenAI/Gemini/Groq (formato OpenAI).
        """
        if not self.is_configured:
            raise RuntimeError("LLM API key not configured")

        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        response = await self.client.post(
            f"{self.base_url}/chat/completions",
            json=payload,
        )
        response.raise_for_status()
        data = response.json()

        choice = data["choices"][0]
        content = choice["message"]["content"]

        usage = data.get("usage")
        if usage:
            usage = {
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
            }

        return LLMResponse(
            content=content,
            model=data.get("model", self.model),
            usage=usage,
        )