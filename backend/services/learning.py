"""Learning from you: feedback → preference model (BPR) and → learned compatibility model.

Feedback kinds on a look: like, dislike, save, unsave, wear, skip, replace.
* Preference (BPR) retrains in the background after every feedback event (it takes about a second).
* Compatibility (set-transformer) trains on demand from the Algorithm Lab, from:
    - your looks: worn / liked / saved (positives) vs disliked (negatives) + sampled negatives, and/or
    - distillation: the LLM stylist proposes outfits across many occasions (silver positives), so Fitora can learn a
      fast compatibility model for YOUR wardrobe without any external dataset.
"""
from __future__ import annotations

import logging
import random
from datetime import datetime

from ai.compat import model as compat
from ai.ranking.preference import PreferenceModel, features
from backend import db
from backend.core.config import get_settings
from backend.core.errors import AppError
from backend.services import jobs, recommend

log = logging.getLogger(__name__)

POSITIVE = ("liked", "worn", "saved")
DISTILL_CONTEXTS = [
    ("office", "Client presentation, want to look sharp"), ("office", "Regular day at the office"),
    ("office", "Team offsite, smart but relaxed"), ("casual", "Weekend brunch with friends"),
    ("casual", "Running errands, comfortable"), ("date", "Dinner date at a nice restaurant"),
    ("date", "Coffee date in the afternoon"), ("party", "Friend's birthday party in the evening"),
    ("travel", "Long flight, comfortable but neat"), ("formal", "Formal dinner event"),
    ("ethnic", "Festival celebration with family"), ("lounge", "Relaxed day at home"),
    ("casual", "Movie night out"), ("office", "Interview day"), ("party", "Rooftop drinks after work"),
]


# ------------------------------------------------------------------ feedback
def feedback(look_id: int, kind: str, payload: dict | None = None) -> dict:
    lk = recommend.look(look_id)
    payload = payload or {}
    status_for = {"like": "liked", "dislike": "disliked", "wear": "worn", "skip": "skipped"}
    fields: dict = {}
    if kind in status_for:
        fields["status"] = status_for[kind]
    elif kind == "save":
        fields["saved"] = 1
        if lk["status"] == "shown":
            fields["status"] = "saved"
    elif kind == "unsave":
        fields["saved"] = 0
    else:
        raise AppError(f"Unknown feedback '{kind}'", code="invalid_feedback")
    if kind == "wear":
        stamp = datetime.now().isoformat(timespec="seconds")
        fields["worn_at"] = stamp
        for i in lk["item_ids"]:
            db.execute("UPDATE items SET last_worn=?, wear_count=wear_count+1 WHERE id=?", (stamp, i))
    db.update("looks", look_id, fields)
    db.insert("feedback", {"look_id": look_id, "kind": kind, "value": 1, "payload": payload})
    jobs.enqueue("train_preference")
    return recommend.look(look_id)


def replace(look_id: int, item_id: int, new_item_id: int) -> dict:
    """Swap one piece. Records the new look and a preference pair (new look ≻ old look)."""
    lk = recommend.look(look_id)
    if item_id not in lk["item_ids"]:
        raise AppError("That item is not in this look", code="invalid_item")
    new_ids = [new_item_id if i == item_id else i for i in lk["item_ids"]]
    with jobs.interactive():
        engine, _ = recommend.build(lk["occasion"] or "casual", lk["context"] or "")
        items = [engine.wr.items[i] for i in new_ids if i in engine.wr.items]
        sc = engine.score(items)
        ex = engine.explain({"items": items, "scores": sc, "item_ids": new_ids})
    nid = db.insert("looks", {"request_id": lk["request_id"], "rank": lk["rank"], "algorithm": lk["algorithm"],
                              "source": "replacement", "occasion": lk["occasion"], "context": lk["context"],
                              "title": ex["title"], "item_ids": new_ids,
                              "scores": {k: v for k, v in sc.items() if k != "pref_notes"},
                              "reasons": ex["reasons"], "status": "liked"})
    if lk["status"] in ("shown", "liked", "saved", "skipped"):
        db.update("looks", look_id, {"status": "replaced"})
    db.insert("feedback", {"look_id": nid, "kind": "replace", "value": 1,
                           "payload": {"from_look": look_id, "old_item": item_id, "new_item": new_item_id}})
    jobs.enqueue("train_preference")
    return recommend.look(nid)


# ------------------------------------------------------------------ preference pairs (BPR)
def preference_pairs() -> list[tuple[list[int], list[int]]]:
    pairs = []
    looks = db.query("SELECT id, request_id, item_ids, status, saved FROM looks WHERE source <> 'distill'")
    by_req: dict = {}
    for lk in looks:
        by_req.setdefault(lk["request_id"], []).append(lk)
    for group in by_req.values():
        pos = [g for g in group if g["status"] in POSITIVE or g["saved"]]
        neg = [g for g in group if g["status"] in ("disliked", "skipped", "replaced")]
        if pos:
            neg += [g for g in group if g["status"] == "shown"]
        pairs += [(p["item_ids"], n["item_ids"]) for p in pos for n in neg]
    for fb in db.query("SELECT look_id, payload FROM feedback WHERE kind='replace'"):
        old = db.one("SELECT item_ids FROM looks WHERE id=?", (fb["payload"].get("from_look"),))
        new = db.one("SELECT item_ids FROM looks WHERE id=?", (fb["look_id"],))
        if old and new:
            pairs.append((new["item_ids"], old["item_ids"]))
    for a in db.query("SELECT * FROM arena WHERE winner IN ('a','b')"):
        la = db.one("SELECT item_ids FROM looks WHERE id=?", (a["look_a"],))
        lb = db.one("SELECT item_ids FROM looks WHERE id=?", (a["look_b"],))
        if la and lb:
            pairs.append((la["item_ids"], lb["item_ids"]) if a["winner"] == "a" else (lb["item_ids"], la["item_ids"]))
    return pairs


@jobs.handler("train_preference", ["train"])
def train_preference(job: dict, rep: jobs.Reporter) -> dict:
    s = get_settings()
    emb = s.vision.embedder
    items = {i["id"]: i for i in db.query("SELECT * FROM items")}
    vecs = {i: v for i, (v, _) in db.load_vectors(emb).items()}
    dim = len(next(iter(vecs.values()))) if vecs else 0
    pairs = []
    for p, n in preference_pairs():
        ip, ineg = [items[i] for i in p if i in items], [items[i] for i in n if i in items]
        if ip and ineg:
            pairs.append((features(ip, vecs, dim), features(ineg, vecs, dim)))
    model = PreferenceModel(dim, embedder=emb)
    metrics = rep.run_stage("train", lambda: model.fit(pairs))
    model.save(s.paths.models / "preference")
    return metrics or {}


# ------------------------------------------------------------------ compatibility model
def _compat_dataset(include_distill: bool, include_feedback: bool):
    emb = get_settings().vision.embedder
    items = {i["id"]: i for i in db.query("SELECT * FROM items WHERE status='ready'")}
    vecs = {i: v for i, (v, _) in db.load_vectors(emb).items() if i in items}
    pos_rows = db.query("SELECT item_ids, status, saved, source FROM looks")
    pos, neg_explicit = [], []
    for r in pos_rows:
        ids = [i for i in (r["item_ids"] or []) if i in vecs]
        if len(ids) < 3:
            continue
        if (include_distill and r["source"] == "distill") or (include_feedback and r["source"] != "distill" and
                                                              (r["status"] in POSITIVE or r["saved"])):
            pos.append(ids)
        elif include_feedback and r["status"] == "disliked":
            neg_explicit.append(ids)
    pos = [list(x) for x in dict.fromkeys(tuple(p) for p in pos)]
    pool: dict[str, list[int]] = {}
    for i, it in items.items():
        if i in vecs:
            pool.setdefault(it["category"], []).append(i)
    cat_of = {i: items[i]["category"] for i in vecs}
    negs = compat.make_negatives(pos, pool, cat_of, vecs, per_pos=3, rng=random.Random(7)) + neg_explicit
    to_outfit = lambda ids: compat.Outfit([vecs[i] for i in ids], [cat_of[i] for i in ids])  # noqa: E731
    return [to_outfit(p) for p in pos], [to_outfit(n) for n in negs], emb, (len(next(iter(vecs.values()))) if vecs else 0)


@jobs.handler("train_compat", ["collect", "train", "evaluate"])
def train_compat(job: dict, rep: jobs.Reporter) -> dict:
    src = (job["params"] or {}).get("source", "feedback")
    data = rep.run_stage("collect", lambda: _compat_dataset("distill" in src or src == "all",
                                                            "feedback" in src or src == "all"))
    pos, neg, emb, dim = data
    if len(pos) < 8:
        raise AppError(f"Need at least 8 positive outfits to train (have {len(pos)}). Wear, like or save more looks, "
                       "or run “Teach from the AI stylist” first.", code="not_enough_data")
    model, metrics = rep.run_stage("train", lambda: compat.train(pos, neg, dim, epochs=40,
                                                                 log=lambda m: rep.progress(None, m)))
    s = get_settings()
    mid = db.insert("compat_models", {"source": src, "embedder": emb, "n_pos": len(pos), "n_neg": len(neg),
                                      "metrics": metrics, "path": ""})
    path = s.paths.models / f"compat_{mid}.pt"

    def finish():
        compat.save(model, path, {"dim": dim, "embedder": emb, "source": src, **metrics})
        good = (metrics.get("val_auc") or 0) >= 0.6
        if good:
            db.execute("UPDATE compat_models SET active=0 WHERE embedder=?", (emb,))
        db.update("compat_models", mid, {"path": str(path), "active": 1 if good else 0})
        return good

    activated = rep.run_stage("evaluate", finish)
    return {"model_id": mid, "activated": bool(activated), **metrics, "n_pos": len(pos), "n_neg": len(neg)}


@jobs.handler("distill", ["generate", "train"])
def distill(job: dict, rep: jobs.Reporter) -> dict:
    """LLM stylist → silver positive outfits for your wardrobe → train the compatibility model on them."""
    n = int((job["params"] or {}).get("contexts", 10))
    contexts = DISTILL_CONTEXTS[:max(1, min(n, len(DISTILL_CONTEXTS)))]
    made = 0

    def generate():
        nonlocal made
        for k, (occ, text) in enumerate(contexts):
            engine, _ = recommend.build(occ, text, use_weather=False)
            try:
                outs = recommend._llm_stylist(engine, 3)
            except Exception as e:  # noqa: BLE001 - keep going; report at the end
                log.warning("distill context failed: %s", e)
                continue
            for o in outs:
                db.insert("looks", {"algorithm": "llm", "source": "distill", "occasion": occ, "context": text,
                                    "title": o.get("title"), "item_ids": o["item_ids"], "status": "silver",
                                    "scores": {}, "reasons": []})
                made += 1
            rep.progress((k + 1) / len(contexts), f"{made} stylist outfits from {k + 1} of {len(contexts)} occasions")

    rep.run_stage("generate", generate)
    rep.run_stage("train", lambda: jobs.enqueue("train_compat", params={"source": "all"}, dedupe=True))
    return {"silver_outfits": made}


def models() -> list[dict]:
    return db.query("SELECT * FROM compat_models ORDER BY id DESC")


def activate(model_id: int, on: bool = True) -> None:
    row = db.one("SELECT * FROM compat_models WHERE id=?", (model_id,))
    if not row:
        raise AppError("Model not found", code="not_found", status_code=404)
    if on:
        db.execute("UPDATE compat_models SET active=0 WHERE embedder=?", (row["embedder"],))
    db.update("compat_models", model_id, {"active": 1 if on else 0})
