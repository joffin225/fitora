"""Pick the LLM client from settings. Cloud providers are refused unless llm.allow_external is true."""
from __future__ import annotations

import threading

from ai.llm.base import LLMClient, LLMError
from backend.core.config import get_settings, is_local_url

_lock = threading.Lock()
_client: LLMClient | None = None
_key = None


class BlockedClient(LLMClient):
    provider = "blocked"
    local = False

    def generate_json(self, *a, **k):
        raise LLMError("External AI providers are disabled. Enable them in Settings → AI models (privacy), "
                       "or switch back to a local model.")

    def health(self) -> dict:
        return {"ok": False, "local": False, "model": self.model,
                "message": "External AI is disabled for privacy. Enable it in Settings or use a local model."}


def get_llm() -> LLMClient:
    global _client, _key
    s = get_settings().llm
    key = (s.provider, s.model, s.text_model, s.base_url, s.api_key, s.allow_external)
    with _lock:
        if _client is not None and key == _key:
            return _client
        if s.provider == "fake":
            from ai.llm.fake import FakeLLM
            _client = FakeLLM("fake")
        elif s.provider == "ollama":
            from ai.llm.ollama import OllamaClient
            _client = OllamaClient(s.model, s.text_model, base_url=s.base_url, num_ctx=s.num_ctx, timeout=s.timeout)
        else:
            from ai.llm.openai_compat import OpenAICompatClient
            if not (s.allow_external or is_local_url(s.base_url)):
                _client = BlockedClient(s.model)
            else:
                _client = OpenAICompatClient(s.model, s.text_model, base_url=s.base_url, api_key=s.api_key,
                                             timeout=s.timeout, provider=s.provider)
        _key = key
        return _client
