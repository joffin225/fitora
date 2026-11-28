"""LLM client interface. Every call asks for JSON matching a schema; replies are parsed and validated."""
from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod


class LLMError(RuntimeError):
    pass


class LLMClient(ABC):
    provider = "base"
    local = True

    def __init__(self, model: str, text_model: str = "", **_):
        self.model = model
        self.text_model = text_model or model

    @abstractmethod
    def generate_json(self, prompt: str, schema: dict, *, images: list[str] | None = None, system: str | None = None,
                      temperature: float = 0.1, text_only: bool = False, hint: str | None = None) -> dict:
        """Return a dict matching `schema`. `images` are base64 JPEGs. `hint` is only used by the fake client."""

    @abstractmethod
    def health(self) -> dict:
        """{"ok": bool, "message": str, "model": str, "local": bool}"""


def parse_json(content: str) -> dict:
    text = (content or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        a, b = text.find("{"), text.rfind("}")
        if a != -1 and b > a:
            try:
                return json.loads(text[a:b + 1])
            except json.JSONDecodeError:
                pass
    raise LLMError(f"Model returned non-JSON: {content[:300]}")


def check_required(data: dict, schema: dict) -> list[str]:
    """Shallow validation: required keys present and enum values legal. Returns a list of problems."""
    problems = []
    props = schema.get("properties", {})
    for k in schema.get("required", []):
        if k not in data:
            problems.append(f"missing field '{k}'")
    for k, spec in props.items():
        if k in data and "enum" in spec and data[k] not in spec["enum"]:
            problems.append(f"'{k}' must be one of {spec['enum']}")
    return problems
