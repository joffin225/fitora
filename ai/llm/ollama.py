"""Local open-weight models through Ollama's native API (JSON-schema `format`, images, keep-alive)."""
from __future__ import annotations

import httpx

from ai.llm.base import LLMClient, LLMError, check_required, parse_json


class OllamaClient(LLMClient):
    provider = "ollama"
    local = True

    def __init__(self, model: str, text_model: str = "", base_url: str = "http://localhost:11434",
                 num_ctx: int = 8192, timeout: float = 600, **_):
        super().__init__(model, text_model)
        self.base = base_url.rstrip("/")
        self.num_ctx, self.timeout = num_ctx, timeout

    def generate_json(self, prompt, schema, *, images=None, system=None, temperature=0.1, text_only=False, hint=None):
        model = self.text_model if text_only else self.model
        messages = [{"role": "system", "content": system}] if system else []
        msg = {"role": "user", "content": prompt}
        if images:
            msg["images"] = images
        messages.append(msg)
        last = ""
        for attempt in range(3):  # schema-constrained, then up to 2 re-asks quoting the problem
            payload = {"model": model, "messages": messages, "stream": False, "format": schema, "keep_alive": "30m",
                       "options": {"temperature": temperature, "num_ctx": self.num_ctx}}
            try:
                r = httpx.post(f"{self.base}/api/chat", json=payload, timeout=self.timeout)
            except httpx.HTTPError as e:
                raise LLMError(f"Cannot reach Ollama at {self.base}: {e}") from e
            if r.status_code != 200:
                raise LLMError(f"Ollama error {r.status_code}: {r.text[:300]}")
            content = r.json().get("message", {}).get("content", "")
            try:
                data = parse_json(content)
            except LLMError as e:
                last = str(e)
                data = None
            problems = check_required(data, schema) if isinstance(data, dict) else ["reply was not a JSON object"]
            if not problems:
                return data
            last = "; ".join(problems)
            messages = messages + [{"role": "assistant", "content": content},
                                   {"role": "user", "content": f"Fix these problems and reply with JSON only: {last}"}]
        raise LLMError(f"Model reply failed validation: {last}")

    def health(self) -> dict:
        try:
            r = httpx.get(f"{self.base}/api/tags", timeout=4)
            names = [m["name"] for m in r.json().get("models", [])]
        except (httpx.HTTPError, ValueError):
            return {"ok": False, "local": True, "model": self.model,
                    "message": "Ollama is not running. Start it (brew services start ollama, or open the Ollama app)."}
        missing = [m for m in {self.model, self.text_model} if m not in names and f"{m}:latest" not in names]
        if missing:
            return {"ok": False, "local": True, "model": self.model, "installed": names,
                    "message": f"Model not installed: run  ollama pull {missing[0]}"}
        return {"ok": True, "local": True, "model": self.model, "installed": names, "message": "Ready"}

    def unload(self) -> None:
        try:
            httpx.post(f"{self.base}/api/generate", json={"model": self.model, "keep_alive": 0}, timeout=10)
        except httpx.HTTPError:
            pass
