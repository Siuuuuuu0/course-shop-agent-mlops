from __future__ import annotations

import json
import urllib.error
import urllib.request


class LLMError(RuntimeError):
    pass


class ChatCompletionsClient:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 90):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def complete(self, messages: list[dict[str, str]], max_tokens: int = 256) -> tuple[str, dict]:
        if not self.api_key:
            raise LLMError("LLM_API_KEY не задан. Добавьте его в локальный .env.")
        body = json.dumps(
            {
                "model": self.model,
                "stream": False,
                "temperature": 0,
                "max_tokens": max_tokens,
                "messages": messages,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        request = urllib.request.Request(
            self.url,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.load(response)
        except urllib.error.HTTPError as exc:
            raise LLMError(f"LLM endpoint вернул HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise LLMError("LLM endpoint недоступен или вернул некорректный ответ.") from exc
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("В ответе LLM отсутствует сообщение.") from exc
        if not isinstance(content, str):
            raise LLMError("LLM вернула неподдерживаемый формат сообщения.")
        return content, payload.get("usage") or {}

