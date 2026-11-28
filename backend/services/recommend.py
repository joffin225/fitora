"""Recommendation service: builds the ranking engine from your data and runs one of five algorithms.

| algorithm   | what it does                                                                     |
|-------------|----------------------------------------------------------------------------------|
| hybrid      | Fitora's ranker: retrieval → exhaustive assembly → hybrid score → MMR diversity   |
| hybrid_llm  | hybrid shortlist of complete outfits, then the LLM picks 3 and writes the notes  |
| llm         | v0.1 baseline: the LLM composes outfits from a rules shortlist                    |
| rules       | hybrid without embeddings (attributes + colour theory only)                      |
| similarity  | naive visual-similarity pairing (a baseline that shows similarity ≠ compatibility)|
"""
from __future__ import annotations

import logging
import time

from ai.llm.base import LLMError
from ai.llm.factory import get_llm
from ai.prompts.loader import load as load_prompt
from ai.ranking.engine import Context, Engine, Wardrobe, similarity_baseline, title_for
from ai.ranking.preference import PreferenceModel
from ai.vision import zero_shot
from ai.vision.embedders import get_embedder
from backend import db
from backend.core.config import get_settings
from backend.core.errors import AppError
from backend.services import jobs, weather

log = logging.getLogger(__name__)

ALGORITHMS = {
    "hybrid": "Hybrid ranker",
    "hybrid_llm": "Hybrid + AI stylist",
    "llm": "AI stylist only",
    "rules": "Rules only",
    "similarity": "Visual similarity",
}
PUBLIC_ITEM = ("id", "name", "category", "subtype", "primary_color", "pattern", "formality", "image", "review_state",
               "last_worn", "wear_count")

_compat_cache: dict = {"key": None, "model": None, "meta": None}


def public(it: dict) -> dict:
    return {k: it.get(k) for k in PUBLIC_ITEM}


def load_profile() -> dict:
    return db.one("SELECT * FROM profile WHERE id=1") or {}


def active_compat(embedder: str):
    row = db.one("SELECT * FROM compat_models WHERE active=1 AND embedder=? ORDER BY id DESC LIMIT 1", (embedder,))
    if not row:
        return None, None
    if _compat_cache["key"] != row["id"]:
        try:
            from pathlib import Path

            from ai.compat.model import load
            path = Path(row["path"])
            if not path.exists():  # data folder was moved: look next to the other models
                path = get_settings().paths.models / path.name
            model, meta = load(path)
            _compat_cache.update(key=row["id"], model=model, meta={**meta, "id": row["id"]})
        except Exception as e:  # noqa: BLE001 - missing torch / file: fall back to zero-shot compatibility
            log.warning("compatibility model %s unavailable: %s", row["id"], e)
            return None, None
    return _compat_cache["model"], _compat_cache["meta"]


def preference_model(dim: int, embedder: str) -> PreferenceModel:
    return PreferenceModel.load(get_settings().paths.models / "preference", dim, embedder)


def build(occasion: str, context: str, *, algorithm: str = "hybrid", weights: dict | None = None,
          weather_override: dict | None = None, use_weather: bool = True) -> tuple[Engine, dict]:
    s = get_settings()
    items = {i["id"]: i for i in db.query("SELECT * FROM items WHERE status='ready' AND active=1")}
    emb_key = s.vision.embedder
    vec_rows = db.load_vectors(emb_key, items.keys())
    vecs = {i: v for i, (v, _) in vec_rows.items()}
    styles = {i: st for i, (_, st) in vec_rows.items()}
    profile = load_profile()
    w = weather_override if weather_override is not None else (
        weather.today(profile.get("city", "")) if (use_weather and s.weather.enabled) else None)
    ctx = Context(occasion=occasion or "casual", text=context or "", weather=w)
    use_emb = algorithm != "rules" and bool(vecs)
    q = None
    if use_emb:
        try:
            q = zero_shot.query_vector(get_embedder(emb_key, s.vision.device), ctx.occasion, ctx.text)
        except Exception as e:  # noqa: BLE001
            log.warning("query embedding failed: %s", e)
    model, meta = active_compat(emb_key) if use_emb else (None, None)
    dim = len(next(iter(vecs.values()))) if vecs else 0
    engine = Engine(Wardrobe(items, vecs, styles), ctx, weights=weights or vars(s.recommend.weights),
                    query_vec=q, compat_model=model, compat_meta=meta,
                    preference=preference_model(dim, emb_key), profile=profile,
                    shortlist=vars(s.recommend.shortlist), use_embeddings=use_emb)
    return engine, {"weather": w, "embedder": emb_key if use_emb else None,
                    "compat_model": (meta or {}).get("id")}


def _decorate(engine: Engine, outfits: list[dict], algorithm: str) -> list[dict]:
    out = []
    for o in outfits:
        ex = engine.explain(o)
        o.setdefault("title", ex["title"])
        o["reasons"] = (o.get("reasons") or []) + ex["reasons"]
        o["algorithm"] = algorithm
        out.append(o)
    return out


def _llm_stylist(engine: Engine, k: int) -> list[dict]:
    sl = engine.shortlist()
    lines = []
    for cat, title in (("top", "TOPS"), ("bottom", "BOTTOMS"), ("footwear", "FOOTWEAR"),
                       ("outerwear", "OUTERWEAR (optional)"), ("accessory", "ACCESSORIES (optional)")):
        rows = "\n".join(f"  #{i['id']}: {i.get('name')} | {i.get('subtype')} | colours: "
                         f"{', '.join(i.get('colors') or [i.get('primary_color') or '?'])} | {i.get('pattern')} | "
                         f"formality {i.get('formality')} | suits: {', '.join(i.get('occasions') or [])}"
                         for i in sl.get(cat, [])) or "  (none)"
        lines.append(f"{title}:\n{rows}")
    prof = engine.profile.get("analysis") or {}
    body = (f"OCCASION: {engine.ctx.occasion}\nCONTEXT: {engine.ctx.text or '(none)'}\n"
            f"WEATHER: {weather.describe(engine.ctx.weather)}\nCLIENT: {prof.get('summary', 'No profile yet.')}\n"
            f"Flattering colours: {', '.join(prof.get('flattering_colors') or [])}\n\n" + "\n\n".join(lines))
    p = load_prompt("stylist")
    schema = {"type": "object", "properties": {"outfits": {"type": "array", "items": {"type": "object", "properties": {
        "title": {"type": "string"}, "top_id": {"type": "integer"}, "bottom_id": {"type": "integer"},
        "footwear_id": {"type": "integer"}, "outerwear_id": {"type": "integer"},
        "accessory_ids": {"type": "array", "items": {"type": "integer"}}, "why": {"type": "string"},
        "styling_tips": {"type": "array", "items": {"type": "string"}}, "confidence": {"type": "integer"}},
        "required": ["title", "top_id", "bottom_id", "footwear_id", "outerwear_id", "accessory_ids", "why",
                     "styling_tips", "confidence"]}}, "notes": {"type": "string"}}, "required": ["outfits", "notes"]}
    raw = get_llm().generate_json(p["user"].replace("{body}", body), schema, system=p["system"], temperature=0.6,
                                  text_only=True)
    by = {c: {i["id"]: i for i in sl.get(c, [])} for c in sl}
    out, seen = [], set()
    for o in raw.get("outfits", []):
        t, b, f = by["top"].get(o.get("top_id")), by["bottom"].get(o.get("bottom_id")), by["footwear"].get(o.get("footwear_id"))
        if not (t and b and f) or (t["id"], b["id"], f["id"]) in seen:
            continue  # guardrail: the LLM may only use real items in the right slot
        seen.add((t["id"], b["id"], f["id"]))
        extra = [by.get("outerwear", {}).get(o.get("outerwear_id") or 0)] + \
                [by.get("accessory", {}).get(a) for a in o.get("accessory_ids") or []]
        items = [t, b, f] + [x for x in extra if x]
        out.append({"item_ids": [i["id"] for i in items], "items": items, "scores": engine.score(items),
                    "title": o.get("title") or title_for(items), "why": o.get("why"), "tips": o.get("styling_tips", []),
                    "reasons": [{"signal": "stylist", "text": o.get("why") or "", "tone": "neutral"}]})
    return out[:k]


def _hybrid_llm(engine: Engine, cands: list[dict], k: int) -> list[dict]:
    pool = engine.diversify(cands, k=8, lam=0.6)
    blocks = []
    for n, o in enumerate(pool):
        desc = "; ".join(f"{i['category']}: {i.get('name')} ({i.get('primary_color')}, formality {i.get('formality')})"
                         for i in o["items"])
        sc = o["scores"]
        sig = ", ".join(f"{p}: {v['why']}" for p, v in sc["parts"].items() if v["why"])
        blocks.append(f"[{n}] {desc}\n    scores: overall {sc['final']:.2f}, compatibility {sc['compatibility']:.2f}, "
                      f"context {sc['context']:.2f}, preference {sc['preference']:.2f} | {sig}")
    body = (f"OCCASION: {engine.ctx.occasion}\nCONTEXT: {engine.ctx.text or '(none)'}\n"
            f"WEATHER: {weather.describe(engine.ctx.weather)}\n\nCANDIDATES:\n" + "\n".join(blocks))
    p = load_prompt("rerank")
    schema = {"type": "object", "properties": {"picks": {"type": "array", "items": {"type": "object", "properties": {
        "candidate": {"type": "integer"}, "title": {"type": "string"}, "why": {"type": "string"},
        "tips": {"type": "array", "items": {"type": "string"}}}, "required": ["candidate", "title", "why", "tips"]}},
        "notes": {"type": "string"}}, "required": ["picks", "notes"]}
    raw = get_llm().generate_json(p["user"].replace("{body}", body), schema, system=p["system"], temperature=0.4,
                                  text_only=True)
    out, used = [], set()
    for pk in raw.get("picks", []):
        n = pk.get("candidate")
        if isinstance(n, int) and 0 <= n < len(pool) and n not in used:
            used.add(n)
            o = dict(pool[n])
            o.update(title=pk.get("title") or None, why=pk.get("why"), tips=pk.get("tips", []),
                     reasons=[{"signal": "stylist", "text": pk.get("why") or "", "tone": "neutral"}])
            if not o["title"]:
                o.pop("title")
            out.append(o)
    return out[:k]


def run(engine: Engine, algorithm: str, k: int, anchor_id: int | None = None,
        exclude: set[int] | None = None) -> tuple[list[dict], str | None]:
    """Returns (outfits, fallback_note). LLM-based algorithms fall back to hybrid when the model fails."""
    anchor = engine.wr.items.get(anchor_id) if anchor_id else None
    lam = get_settings().recommend.diversity_lambda
    note = None
    if algorithm == "similarity":
        outs = similarity_baseline(engine, k)
    elif algorithm == "llm" and not anchor:
        try:
            outs = _llm_stylist(engine, k)
        except LLMError as e:
            outs, note = [], f"AI stylist unavailable ({e}); showing the hybrid ranker instead."
    else:
        cands = engine.assemble(anchor, exclude)
        outs = []
        if algorithm == "hybrid_llm":
            try:
                outs = _hybrid_llm(engine, cands, k)
            except LLMError as e:
                note = f"AI stylist unavailable ({e}); showing the hybrid ranker instead."
        if not outs:
            outs = engine.diversify(cands, k=k, lam=lam)
    if not outs and algorithm in ("llm", "similarity"):
        outs = engine.diversify(engine.assemble(anchor, exclude), k=k, lam=lam)
        note = note or "That algorithm found nothing valid; showing the hybrid ranker instead."
    return _decorate(engine, outs, algorithm), note


def recommend(occasion: str, context: str = "", *, algorithm: str | None = None, k: int | None = None,
              exclude_ids: list[int] | None = None, anchor_id: int | None = None, source: str = "recommendation",
              weights: dict | None = None) -> dict:
    s = get_settings()
    algorithm = algorithm or s.recommend.algorithm
    if algorithm not in ALGORITHMS:
        raise AppError(f"Unknown algorithm '{algorithm}'", code="invalid_algorithm")
    k = k or s.recommend.results
    t0 = time.time()
    with jobs.interactive():
        engine, meta = build(occasion, context, algorithm=algorithm, weights=weights)
        missing = [c for c in ("top", "bottom", "footwear") if not engine.wr.slot(c)]
        if missing:
            return {"outfits": [], "weather": meta["weather"], "algorithm": algorithm,
                    "error": f"Your wardrobe has no tagged {', '.join(missing)} yet. Add or tag some items first."}
        outfits, note = run(engine, algorithm, k, anchor_id, set(exclude_ids or []))
    ms = int((time.time() - t0) * 1000)
    rid = db.insert("requests", {"occasion": occasion, "context": context, "algorithm": algorithm,
                                 "weather": meta["weather"], "duration_ms": ms, "anchor_item_id": anchor_id,
                                 "params": {"weights": engine.w, "embedder": meta["embedder"],
                                            "compat_model": meta["compat_model"]}})
    for rank, o in enumerate(outfits):
        o["look_id"] = db.insert("looks", {
            "request_id": rid, "rank": rank, "algorithm": algorithm, "source": source, "occasion": occasion,
            "context": context, "title": o.get("title"), "item_ids": o["item_ids"],
            "scores": {k2: v for k2, v in o["scores"].items() if k2 != "pref_notes"},
            "reasons": o.get("reasons", []), "tips": o.get("tips", []), "why": o.get("why")})
        o["items"] = [public(i) for i in o["items"]]
    return {"request_id": rid, "outfits": outfits, "weather": meta["weather"], "algorithm": algorithm,
            "algorithm_label": ALGORITHMS[algorithm], "duration_ms": ms, "note": note,
            "compat_model": meta["compat_model"]}


def look(look_id: int) -> dict:
    lk = db.one("SELECT * FROM looks WHERE id=?", (look_id,))
    if not lk:
        from backend.core.errors import NotFound
        raise NotFound("Look not found")
    items = {i["id"]: i for i in db.query(
        f"SELECT * FROM items WHERE id IN ({','.join('?' * len(lk['item_ids'] or [0]))})", lk["item_ids"] or [0])}
    lk["items"] = [public(items[i]) for i in lk["item_ids"] or [] if i in items]
    return lk


def alternatives(look_id: int, item_id: int, k: int = 5) -> list[dict]:
    lk = look(look_id)
    with jobs.interactive():
        engine, _ = build(lk["occasion"] or "casual", lk["context"] or "")
        if item_id not in engine.wr.items:
            raise AppError("That item is not available", code="item_unavailable")
        alts = engine.alternatives([i for i in lk["item_ids"] if i in engine.wr.items], item_id, k)
    return [{"item": public(a["item"]), "delta": a["delta"], "final": a["scores"]["final"],
             "item_ids": a["item_ids"]} for a in alts]
