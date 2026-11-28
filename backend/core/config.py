"""Fitora settings.

Precedence (later wins):  configs/settings.yaml  →  FITORA_* environment variables / .env  →  runtime overrides
saved from the Settings page in <home>/settings.json.
"""
from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import yaml

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULTS_FILE = ROOT_DIR / "configs" / "settings.yaml"

ENV_MAP = {
    "FITORA_HOME": "storage.home", "FITORA_SEED_DIR": "storage.seed_dir",
    "FITORA_HOST": "app.host", "FITORA_PORT": "app.port", "FITORA_LOG_LEVEL": "app.log_level",
    "FITORA_UI_PASSWORD": "app.ui_password", "FITORA_API_KEY": "app.api_key",
    "FITORA_SESSION_SECRET": "app.session_secret", "FITORA_DESKTOP": "app.desktop",
    "FITORA_LLM_PROVIDER": "llm.provider", "FITORA_LLM_MODEL": "llm.model", "FITORA_LLM_TEXT_MODEL": "llm.text_model",
    "FITORA_LLM_BASE_URL": "llm.base_url", "FITORA_LLM_API_KEY": "llm.api_key",
    "FITORA_ALLOW_EXTERNAL_LLM": "llm.allow_external",
    "FITORA_EMBEDDER": "vision.embedder", "FITORA_DEVICE": "vision.device",
    "FITORA_TAGGING": "tagging.strategy", "FITORA_ALGORITHM": "recommend.algorithm",
    "FITORA_WEATHER": "weather.enabled",
}
# Keys the Settings page may change at runtime (persisted to <home>/settings.json).
RUNTIME_KEYS = {
    "llm.provider", "llm.model", "llm.text_model", "llm.base_url", "llm.api_key", "llm.allow_external",
    "vision.embedder", "tagging.strategy", "recommend.algorithm", "recommend.weights",
    "recommend.diversity_lambda", "weather.enabled",
}
PROVIDER_DEFAULTS = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY", "gemini-3.8-flash"),
    "openai": ("https://api.openai.com/v1/", "OPENAI_API_KEY", ""),
}

_lock = threading.Lock()
_cache: SimpleNamespace | None = None


def _load_dotenv() -> None:
    for f in (os.environ.get("FITORA_ENV_FILE"), ROOT_DIR / ".env"):
        if f and Path(f).is_file():
            for line in Path(f).read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _coerce(value: str, current: Any) -> Any:
    if isinstance(current, bool):
        return value.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(current, int):
        try:
            return int(value)
        except ValueError:
            return current
    if isinstance(current, float):
        try:
            return float(value)
        except ValueError:
            return current
    return value


def _get(d: dict, dotted: str) -> Any:
    for part in dotted.split("."):
        d = d.get(part, {}) if isinstance(d, dict) else {}
    return d


def _set(d: dict, dotted: str, value: Any) -> None:
    *parents, last = dotted.split(".")
    for p in parents:
        d = d.setdefault(p, {})
    d[last] = value


def _ns(obj: Any) -> Any:
    if isinstance(obj, dict):
        return SimpleNamespace(**{k: _ns(v) for k, v in obj.items()})
    return obj


def home_dir(raw: dict) -> Path:
    h = _get(raw, "storage.home")
    return Path(h).expanduser() if h else ROOT_DIR / "data"


def runtime_file(raw: dict) -> Path:
    return home_dir(raw) / "settings.json"


def build_raw() -> dict:
    _load_dotenv()
    raw = yaml.safe_load(DEFAULTS_FILE.read_text()) or {}
    for env, key in ENV_MAP.items():
        if os.environ.get(env) not in (None, ""):
            _set(raw, key, _coerce(os.environ[env], _get(raw, key)))
    rf = runtime_file(raw)
    if rf.is_file():
        try:
            for key, value in json.loads(rf.read_text()).items():
                if key in RUNTIME_KEYS:
                    _set(raw, key, value)
        except (OSError, ValueError):
            pass
    llm = raw["llm"]
    if llm["provider"] in PROVIDER_DEFAULTS:
        base, key_env, model = PROVIDER_DEFAULTS[llm["provider"]]
        if not llm.get("base_url") or "11434" in llm["base_url"]:
            llm["base_url"] = base
        llm["api_key"] = llm.get("api_key") or os.environ.get(key_env, "")
        if not llm.get("model") or llm["model"].startswith(("qwen", "gemma", "llama", "minicpm")):
            llm["model"] = model or llm["model"]
    return raw


def get_settings() -> SimpleNamespace:
    global _cache
    with _lock:
        if _cache is None:
            raw = build_raw()
            s = _ns(copy.deepcopy(raw))
            s.raw = raw
            s.home = home_dir(raw)
            s.paths = SimpleNamespace(
                db=s.home / "fitora.db", images=s.home / "images", thumbs=s.home / "thumbs",
                models=s.home / "models", runtime=runtime_file(raw), logs=s.home / "logs",
            )
            seed = Path(raw["storage"]["seed_dir"]).expanduser()
            s.seed_dir = seed if seed.is_absolute() else ROOT_DIR / seed
            for p in (s.home, s.paths.images, s.paths.thumbs, s.paths.models, s.paths.logs):
                p.mkdir(parents=True, exist_ok=True)
            _cache = s
        return _cache


def reload_settings() -> SimpleNamespace:
    global _cache
    with _lock:
        _cache = None
    return get_settings()


def save_runtime(changes: dict) -> SimpleNamespace:
    """Persist allowed runtime changes (from the Settings page) and reload."""
    s = get_settings()
    current = {}
    if s.paths.runtime.is_file():
        try:
            current = json.loads(s.paths.runtime.read_text())
        except ValueError:
            current = {}
    for key, value in changes.items():
        if key in RUNTIME_KEYS:
            current[key] = value
    s.paths.runtime.write_text(json.dumps(current, indent=2))
    return reload_settings()


def is_local_url(url: str) -> bool:
    return any(h in (url or "") for h in ("localhost", "127.0.0.1", "0.0.0.0", "host.docker.internal", "ollama:"))
