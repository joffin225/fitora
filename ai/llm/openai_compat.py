"""Any OpenAI-compatible Chat Completions API: Gemini, OpenAI, Groq, OpenRouter, Together, vLLM, LM Studio, Ollama /v1."""
from __future__ import annotations

import json

import httpx

from ai.llm.base import LLMClient, LLMError, check_required, parse_json
from backend.core.config import is_local_url


class OpenAICompatClient(LLMClient):
    provider = "openai"

    def __init__(self, model: str, text_model: str = "", base_url: str = "", api_key: str = "", timeout: float = 600,
                 provider: str = "openai", **_):
        super().__init__(model, text_model)
        self.base = (base_url or "https://api.openai.com/v1/").rstrip("/") + "/"
        self.key, self.timeout, self.provider = api_key, timeout, provider
        self.local = is_local_url(self.base)

    def _post(self, payload: dict) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        try:
            return httpx.post(f"{self.base}chat/completions", json=payload, headers=headers, timeout=self.timeout)
        except httpx.HTTPError as e:
            raise LLMError(f"Cannot reach {self.base}: {e}") from e

    def generate_json(self, prompt, schema, *, images=None, system=None, temperature=0.1, text_only=False, hint=None):
        model = self.text_model if text_only else self.model
        # The schema also goes in the prompt: some providers only loosely honour response_format.
        content = [{"type": "text", "text": f"{prompt}\n\nReply with ONLY a JSON object matching this JSON schema:\n"
                                            f"{json.dumps(schema)}"}]
        for b64 in images or []:
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": content}]
        formats = [{"type": "json_schema", "json_schema": {"name": "result", "schema": schema}}, {"type": "json_object"}]
        last = ""
        for fmt in formats:
            r = self._post({"model": model, "messages": messages, "temperature": temperature, "response_format": fmt})
            if r.status_code == 200:
                data = parse_json(r.json()["choices"][0]["message"].get("content") or "")
                problems = check_required(data, schema)
                if not problems:
                    return data
                last = "; ".join(problems)
                continue
            last = f"{self.provider} error {r.status_code}: {r.text[:300]}"
            if r.status_code not in (400, 422):
                break
        raise LLMError(last)

    def health(self) -> dict:
        if not self.model:
            return {"ok": False, "local": self.local, "model": "", "message": "Choose a model for this provider"}
        if not (self.key or self.local):
            return {"ok": False, "local": self.local, "model": self.model,
                    "message": f"Missing API key for {self.provider}"}
        return {"ok": True, "local": self.local, "model": self.model, "message": "Configured"}
