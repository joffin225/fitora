"""Health checks, stats and runtime settings (what the Settings page shows and changes)."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta
from importlib.util import find_spec

from ai.llm.factory import get_llm
from ai.vision.embedders import MODELS, loaded
from backend import db
from backend.core.config import get_settings, save_runtime
from backend.core.errors import AppError
from backend.services import jobs
from backend.version import APP_NAME, VERSION


def health() -> dict:
    s = get_settings()
    llm = get_llm()
    lh = llm.health()
    emb_key = s.vision.embedder
    torch_ok = emb_key == "fake" or bool(find_spec("torch"))
    emb = {"ok": torch_ok, "model": emb_key, "label": MODELS.get(emb_key, {}).get("label", emb_key),
           "loaded": loaded(emb_key),
           "message": "Ready" if torch_ok else "PyTorch is not installed: pip install -r requirements.txt"}
    disk = shutil.disk_usage(s.home)
    checks = {
        "llm": {**lh, "provider": llm.provider},
        "embedder": emb,
        "storage": {"ok": disk.free > 2e9, "free_gb": round(disk.free / 1e9, 1), "path": str(s.home),
                    "message": "OK" if disk.free > 2e9 else "Less than 2 GB free"},
    }
    tagging_ok = lh.get("ok") or s.tagging.strategy == "zero-shot"
    return {"app": APP_NAME, "version": VERSION, "ok": bool(emb["ok"] and tagging_ok), "checks": checks,
            "tagging": s.tagging.strategy, "algorithm": s.recommend.algorithm, "desktop": bool(s.app.desktop)}


def stats() -> dict:
    counts = {r["status"]: r["n"] for r in db.query("SELECT status, COUNT(*) n FROM items GROUP BY status")}
    cats = {r["category"]: r["n"] for r in db.query(
        "SELECT category, COUNT(*) n FROM items WHERE status='ready' AND active=1 GROUP BY category")}
    since = (datetime.now() - timedelta(days=30)).isoformat()
    worn = db.query("SELECT item_ids FROM looks WHERE status='worn' AND IFNULL(worn_at, created_at)>=?", (since,))
    worn_items = {i for r in worn for i in (r["item_ids"] or [])}
    active = sum(cats.values())
    shown = db.scalar("SELECT COUNT(*) FROM looks WHERE source='recommendation'") or 0
    accepted = db.scalar("SELECT COUNT(*) FROM looks WHERE source='recommendation' AND "
                         "(status IN ('worn','liked','saved') OR saved=1)") or 0
    return {
        "items": counts, "total_items": sum(counts.values()), "categories": cats, "active_items": active,
        "to_review": db.scalar("SELECT COUNT(*) FROM items WHERE status='ready' AND review_state='suggested'") or 0,
        "flagged": db.scalar("SELECT COUNT(*) FROM items WHERE status='ready' AND review_state='suggested' "
                             "AND flags <> '[]'") or 0,
        "confirmed": db.scalar("SELECT COUNT(*) FROM items WHERE review_state='confirmed'") or 0,
        "processing": counts.get("queued", 0) + counts.get("processing", 0),
        "looks_worn_30d": len(worn), "utilization_30d": round(len(worn_items) / active, 3) if active else 0,
        "acceptance_rate": round(accepted / shown, 3) if shown else None,
        "votes": db.scalar("SELECT COUNT(*) FROM arena WHERE winner IS NOT NULL") or 0,
        "current_job": jobs.state["current"],
        "seed_dir_exists": get_settings().seed_dir.is_dir(), "seed_dir_name": get_settings().seed_dir.name,
    }


def settings_view() -> dict:
    s = get_settings()
    return {
        "llm": {"provider": s.llm.provider, "model": s.llm.model, "text_model": s.llm.text_model,
                "base_url": s.llm.base_url, "api_key_set": bool(s.llm.api_key), "allow_external": s.llm.allow_external},
        "vision": {"embedder": s.vision.embedder, "device": s.vision.device,
                   "options": [{"key": k, **v} for k, v in MODELS.items() if k != "fake"]},
        "tagging": {"strategy": s.tagging.strategy},
        "recommend": {"algorithm": s.recommend.algorithm, "weights": vars(s.recommend.weights),
                      "diversity_lambda": s.recommend.diversity_lambda},
        "weather": {"enabled": s.weather.enabled},
        "storage": {"home": str(s.home), "seed_dir": str(s.seed_dir)},
        "security": {"password_set": bool(s.app.ui_password), "api_key_set": bool(s.app.api_key)},
    }


def update_settings(changes: dict) -> dict:
    flat = {}
    for section, values in (changes or {}).items():
        if isinstance(values, dict) and section != "weights":
            for k, v in values.items():
                flat[f"{section}.{k}"] = v
    if "vision.embedder" in flat and flat["vision.embedder"] not in MODELS:
        raise AppError("Unknown embedding model", code="invalid_setting")
    if "tagging.strategy" in flat and flat["tagging.strategy"] not in ("vlm", "zero-shot"):
        raise AppError("Tagging must be vlm or zero-shot", code="invalid_setting")
    if flat.get("llm.api_key") == "":
        flat.pop("llm.api_key")  # blank field = keep the saved key
    old_emb = get_settings().vision.embedder
    save_runtime(flat)
    if get_settings().vision.embedder != old_emb:
        jobs.enqueue("embed_all")
    return settings_view()
