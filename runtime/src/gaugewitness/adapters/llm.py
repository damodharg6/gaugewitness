"""A language model behind the common chat interface: Ollama, llama.cpp, vLLM and hosted services all have it."""

from typing import Any

import httpx


class LlmUnavailableError(OSError):
    pass


class ChatWriter:
    def __init__(self, url: str, model: str, shape: dict[str, Any], key: str = "", timeout: float = 90) -> None:
        head = {"Authorization": f"Bearer {key}"} if key else {}
        self._http = httpx.AsyncClient(base_url=url.rstrip("/"), headers=head, timeout=timeout)
        self._model, self._shape = model, shape

    async def write(self, system: str, text: str) -> str:
        order = {
            "model": self._model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
            "temperature": 0,
            "seed": 1,
            "max_tokens": 700,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "report", "strict": True, "schema": self._shape},
            },
        }
        try:
            answer = await self._http.post("/v1/chat/completions", json=order)
            answer.raise_for_status()
            return str(answer.json()["choices"][0]["message"]["content"])
        except httpx.HTTPError as error:
            raise LlmUnavailableError(str(error)) from error

    async def close(self) -> None:
        await self._http.aclose()
