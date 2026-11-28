"""Wardrobe: import photos, the item pipeline (embed → tag → check), edits and the review queue.

Pipeline per item (one checkpointed job):
  1. embed  fashion image embedding + zero-shot style distribution (instant, local)
  2. tag    vision-language model tags (or zero-shot tags when tagging.strategy = zero-shot)
  3. check  deterministic guardrails → flags that send the item to the review queue
AI tags stay "suggested" until you confirm them; your edits are never overwritten.
"""
from __future__ import annotations

import logging
import re
import time

import numpy as np

from ai.llm.base import LLMError
from ai.llm.factory import get_llm
from ai.prompts.loader import load as load_prompt
from ai.vision import zero_shot
from ai.vision.embedders import get_embedder
from backend import db
from backend.core.config import get_settings
from backend.core.errors import AppError, NotFound
from backend.services import images, jobs

log = logging.getLogger(__name__)

CATEGORIES = ["top", "bottom", "footwear", "outerwear", "accessory", "other"]
OCCASIONS = ["office", "formal", "casual", "date", "party", "sport", "travel", "lounge", "ethnic"]
SEASONS = ["summer", "monsoon", "winter", "all-season"]
EDITABLE = {"category", "subtype", "name", "primary_color", "colors", "pattern", "material", "fit", "sleeve",
            "formality", "occasions", "seasons", "active", "description"}
CATEGORY_WORDS = {
    "top": ["shirt", "t-shirt", "tee", "polo", "kurta", "sweatshirt", "top"],
    "bottom": ["jogger", "jeans", "trouser", "chino", "shorts", "pants", "dhoti", "cargo"],
    "footwear": ["sneaker", "shoe", "sandal", "slide", "loafer", "boot"],
    "outerwear": ["blazer", "jacket", "hoodie", "coat"],
}
FLAG_TEXT = {
    "name_category_mismatch": "The name doesn't match the category",
    "models_disagree": "The two AI models disagree on the category",
    "low_confidence": "The AI wasn't sure about this one",
    "not_clothing": "The AI didn't see a clothing item",
    "possible_duplicate": "Looks like a duplicate of another item",
    "zero_shot_tags": "Quick tags from image embeddings: please check them",
}

GARMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "is_clothing": {"type": "boolean"}, "category": {"type": "string", "enum": CATEGORIES},
        "subtype": {"type": "string"}, "name": {"type": "string"}, "primary_color": {"type": "string"},
        "colors": {"type": "array", "items": {"type": "string"}}, "pattern": {"type": "string"},
        "material": {"type": "string"}, "fit": {"type": "string"}, "sleeve": {"type": "string"},
        "formality": {"type": "integer", "minimum": 1, "maximum": 5},
        "occasions": {"type": "array", "items": {"type": "string", "enum": OCCASIONS}},
        "seasons": {"type": "array", "items": {"type": "string", "enum": SEASONS}},
        "confidence": {"type": "number"}, "description": {"type": "string"},
    },
    "required": ["is_clothing", "category", "subtype", "name", "primary_color", "colors", "pattern", "material", "fit",
                 "sleeve", "formality", "occasions", "seasons", "confidence", "description"],
}


def embedder_key() -> str:
    return get_settings().vision.embedder


def get_item(item_id: int) -> dict:
    it = db.one("SELECT * FROM items WHERE id=?", (item_id,))
    if not it:
        raise NotFound("Item not found")
    return it


# ------------------------------------------------------------------ adding photos
def add_photo(data: bytes, source: str) -> dict | None:
    h = images.file_hash(data)
    if db.one("SELECT id FROM items WHERE hash=?", (h,)):
        return None
    try:
        _, name = images.ingest(data, "item")
    except Exception as e:  # noqa: BLE001
        raise AppError(f"Could not read {source}: {e}", code="bad_image") from e
    iid = db.insert("items", {"hash": h, "source": source, "image": name, "status": "queued"})
    jobs.enqueue("process_item", iid)
    return get_item(iid)


def import_folder() -> dict:
    seed = get_settings().seed_dir
    if not seed.is_dir():
        raise NotFound(f"Folder not found: {seed}")
    files = sorted(p for p in seed.iterdir() if p.suffix.lower() in images.IMAGE_EXT)
    added = 0
    for p in files:
        try:
            if add_photo(p.read_bytes(), p.name):
                added += 1
        except AppError:
            continue
    return {"found": len(files), "added": added, "skipped": len(files) - added}


# ------------------------------------------------------------------ pipeline
def _embed(item: dict) -> None:
    emb = get_embedder(embedder_key(), get_settings().vision.device)
    vec = emb.embed_images([images.path_of(item["image"])])[0]
    style = zero_shot.style_distribution(emb, vec)[0]
    db.save_vector(item["id"], emb.key, vec, style)


def _has_vector(item_id: int) -> bool:
    return bool(db.one("SELECT 1 AS x FROM item_vectors WHERE item_id=? AND model=?", (item_id, embedder_key())))


def _tag(item: dict) -> None:
    strategy = get_settings().tagging.strategy
    t0 = time.time()
    if strategy == "zero-shot":
        emb = get_embedder(embedder_key(), get_settings().vision.device)
        vec = db.load_vectors(emb.key, [item["id"]])[item["id"]][0]
        tags, source = zero_shot.zero_shot_tags(emb, vec), "zero-shot"
    else:
        llm = get_llm()
        prompt = load_prompt("garment_tagging")
        try:
            tags = llm.generate_json(prompt["user"], GARMENT_SCHEMA, images=[images.for_model(item["image"])],
                                     temperature=0.1, hint=item.get("source"))
            db.insert("model_runs", {"task": "tag", "provider": llm.provider, "model": llm.model,
                                     "prompt_version": prompt["version"], "ms": int((time.time() - t0) * 1000), "ok": 1})
        except LLMError as e:
            db.insert("model_runs", {"task": "tag", "provider": llm.provider, "model": llm.model,
                                     "prompt_version": prompt["version"], "ok": 0, "error": str(e)[:300]})
            raise
        source = "vlm"
    fields = {
        "category": tags["category"] if tags.get("is_clothing", True) else "other",
        "subtype": tags.get("subtype"), "name": tags.get("name"), "primary_color": tags.get("primary_color"),
        "colors": tags.get("colors") or [], "pattern": tags.get("pattern"), "material": tags.get("material"),
        "fit": tags.get("fit"), "sleeve": tags.get("sleeve"),
        "formality": max(1, min(5, int(tags.get("formality") or 3))),
        "occasions": [o for o in tags.get("occasions") or [] if o in OCCASIONS],
        "seasons": [s for s in tags.get("seasons") or [] if s in SEASONS] or ["all-season"],
        "description": tags.get("description"), "confidence": float(tags.get("confidence") or 0.8),
        "tag_source": source,
    }
    if item.get("user_edited"):  # keep the user's corrections; refresh only the description
        fields = {"description": fields["description"], "tag_source": source}
    db.update("items", item["id"], fields)
    if not tags.get("is_clothing", True):
        db.update("items", item["id"], {"flags": ["not_clothing"]})


def check_flags(item: dict) -> list[str]:
    """Deterministic guardrails after the AI step. Flags send the item to the review queue."""
    flags = []
    cat = item.get("category")
    words = f"{item.get('name') or ''} {item.get('subtype') or ''}".lower()
    for other, ws in CATEGORY_WORDS.items():
        if other != cat and any(re.search(rf"\b{w}", words) for w in ws) and \
                not any(re.search(rf"\b{w}", words) for w in CATEGORY_WORDS.get(cat, [])):
            flags.append("name_category_mismatch")
            break
    if (item.get("confidence") or 1) < 0.6:
        flags.append("low_confidence")
    if item.get("tag_source") == "zero-shot":
        flags.append("zero_shot_tags")
    if (item.get("flags") or []) and "not_clothing" in item["flags"]:
        flags.append("not_clothing")
    vecs = db.load_vectors(embedder_key())
    if item["id"] in vecs:
        emb = get_embedder(embedder_key(), get_settings().vision.device)
        v = vecs[item["id"]][0]
        if cat in zero_shot.CATEGORIES and item.get("tag_source") == "vlm":
            probs = zero_shot.category_probs(emb, v)[0]
            best = max(probs, key=probs.get)
            if best != cat and probs[best] >= 0.5:
                flags.append("models_disagree")
        same = db.query("SELECT id FROM items WHERE category=? AND id<>? AND status='ready'", (cat, item["id"]))
        for o in same:
            if o["id"] in vecs and float(vecs[o["id"]][0] @ v) >= 0.97:
                flags.append("possible_duplicate")
                break
    return list(dict.fromkeys(flags))


def _check(item: dict) -> None:
    fresh = get_item(item["id"])
    flags = [] if fresh.get("user_edited") else check_flags(fresh)
    db.update("items", item["id"], {"flags": flags, "status": "ready", "error": None})


@jobs.handler("process_item", ["embed", "tag", "check"])
def process_item(job: dict, rep: jobs.Reporter) -> dict:
    item = get_item(job["target_id"])
    db.update("items", item["id"], {"status": "processing", "error": None})
    try:
        rep.run_stage("embed", lambda: _embed(item), done=lambda: _has_vector(item["id"]))
        rep.run_stage("tag", lambda: _tag(get_item(item["id"])),
                      done=lambda: bool(get_item(item["id"]).get("tag_source")) and not job["params"].get("retag"))
        rep.run_stage("check", lambda: _check(item))
    except Exception as e:
        db.update("items", item["id"], {"status": "error", "error": str(e)[:500]})
        raise
    return {"item_id": item["id"]}


@jobs.handler("embed_all", ["embed"])
def embed_all(job: dict, rep: jobs.Reporter) -> dict:
    """After switching the embedding model: embed every item with the new model (fast, batched)."""
    emb = get_embedder(embedder_key(), get_settings().vision.device)
    have = set(db.load_vectors(emb.key))
    todo = [i for i in db.query("SELECT id, image FROM items WHERE status='ready'") if i["id"] not in have]

    def run():
        for k in range(0, len(todo), 32):
            batch = todo[k:k + 32]
            vecs = emb.embed_images([images.path_of(i["image"]) for i in batch])
            styles = zero_shot.style_distribution(emb, vecs)
            for it, v, st in zip(batch, vecs, styles):
                db.save_vector(it["id"], emb.key, v, st)
            rep.progress((k + len(batch)) / max(len(todo), 1), f"Embedded {k + len(batch)} of {len(todo)}")
        for it in todo:  # guardrails need the vectors (cross-model check, duplicates)
            fresh = get_item(it["id"])
            if not fresh.get("user_edited") and fresh.get("review_state") != "confirmed":
                db.update("items", it["id"], {"flags": check_flags(fresh)})

    rep.run_stage("embed", run)
    return {"embedded": len(todo), "model": emb.key}


# ------------------------------------------------------------------ edits & review
def edit(item_id: int, fields: dict) -> dict:
    get_item(item_id)
    clean = {k: v for k, v in fields.items() if k in EDITABLE}
    if "formality" in clean:
        clean["formality"] = max(1, min(5, int(clean["formality"])))
    if "category" in clean and clean["category"] not in CATEGORIES:
        raise AppError("Unknown category", code="invalid_category")
    if "occasions" in clean:
        clean["occasions"] = [o for o in clean["occasions"] if o in OCCASIONS]
    if "seasons" in clean:
        clean["seasons"] = [s for s in clean["seasons"] if s in SEASONS]
    if set(clean) - {"active"}:
        clean.update({"user_edited": 1, "review_state": "confirmed", "flags": []})
    db.update("items", item_id, clean)
    return get_item(item_id)


def confirm(item_id: int) -> dict:
    get_item(item_id)
    db.update("items", item_id, {"review_state": "confirmed", "flags": []})
    return get_item(item_id)


def confirm_clean() -> int:
    rows = db.query("SELECT id, flags FROM items WHERE status='ready' AND review_state='suggested'")
    ids = [r["id"] for r in rows if not (r["flags"] or [])]
    for i in ids:
        db.update("items", i, {"review_state": "confirmed"})
    return len(ids)


def retag(item_id: int) -> int:
    get_item(item_id)
    db.update("items", item_id, {"status": "queued", "user_edited": 0, "review_state": "suggested", "tag_source": None})
    return jobs.enqueue("process_item", item_id, {"retag": True}, dedupe=False)


def retry_errors() -> int:
    rows = db.query("SELECT id FROM items WHERE status='error'")
    for r in rows:
        db.update("items", r["id"], {"status": "queued"})
        jobs.enqueue("process_item", r["id"])
    return len(rows)


def delete(item_id: int) -> None:
    it = get_item(item_id)
    db.execute("DELETE FROM item_vectors WHERE item_id=?", (item_id,))
    db.execute("DELETE FROM items WHERE id=?", (item_id,))
    images.delete_files(it["image"])


def similar(item_id: int, k: int = 6) -> list[dict]:
    """Visual similarity (not compatibility): nearest items in the fashion embedding space."""
    from ai.index import VectorIndex

    vecs = db.load_vectors(embedder_key())
    if item_id not in vecs or len(vecs) < 2:
        return []
    ids = list(vecs)
    index = VectorIndex(ids, np.stack([vecs[i][0] for i in ids]))
    by_id = {i["id"]: i for i in db.query("SELECT * FROM items WHERE status='ready'")}
    return [{**by_id[i], "similarity": round(s, 3)}
            for i, s in index.search(vecs[item_id][0], k, exclude={item_id}) if i in by_id]


def review_queue() -> list[dict]:
    return db.query("SELECT * FROM items WHERE status='ready' AND review_state='suggested' "
                    "ORDER BY (flags <> '[]') DESC, id")


def list_items() -> list[dict]:
    return db.query("SELECT * FROM items ORDER BY CASE category WHEN 'top' THEN 1 WHEN 'bottom' THEN 2 "
                    "WHEN 'footwear' THEN 3 WHEN 'outerwear' THEN 4 WHEN 'accessory' THEN 5 ELSE 6 END, id")


def ensure_vectors() -> int:
    """Startup: queue embedding for ready items that lack a vector for the current model (e.g. migrated v0.1 data)."""
    vecs = db.load_vectors(embedder_key())
    missing = db.scalar("SELECT COUNT(*) FROM items WHERE status='ready'") - len(vecs)
    if missing > 0:
        jobs.enqueue("embed_all")
    return max(missing, 0)
