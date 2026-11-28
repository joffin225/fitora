"""Algorithm Lab: blind A/B arena with Elo ratings, offline evaluation and ablations, ranking weights."""
from __future__ import annotations

import random
from datetime import datetime, timedelta

from ai.evaluation import metrics as M
from ai.llm.factory import get_llm
from backend import db
from backend.core.config import get_settings, save_runtime
from backend.core.errors import AppError, NotFound
from backend.services import recommend
from backend.services.learning import POSITIVE

LLM_ALGOS = {"llm", "hybrid_llm"}


def _available_algorithms() -> list[str]:
    algos = list(recommend.ALGORITHMS)
    if not get_llm().health().get("ok"):
        algos = [a for a in algos if a not in LLM_ALGOS]
    return algos


def arena_start(occasion: str, context: str) -> dict:
    algos = _available_algorithms()
    counts = {a: 0 for a in algos}
    for r in db.query("SELECT algo_a, algo_b FROM arena"):
        for a in (r["algo_a"], r["algo_b"]):
            if a in counts:
                counts[a] += 1
    # pair the least-tested algorithms first (ties broken randomly) so every pair gets compared
    order = sorted(algos, key=lambda a: (counts[a], random.random()))
    a, b = order[0], order[1]
    ra = recommend.recommend(occasion, context, algorithm=a, k=1, source="arena")
    rb = recommend.recommend(occasion, context, algorithm=b, k=1, source="arena")
    if not ra["outfits"] or not rb["outfits"]:
        raise AppError(ra.get("error") or rb.get("error") or "Not enough tagged items to compare yet",
                       code="not_enough_data")
    if random.random() < 0.5:
        (a, ra), (b, rb) = (b, rb), (a, ra)
    aid = db.insert("arena", {"occasion": occasion, "context": context, "algo_a": a, "algo_b": b,
                              "look_a": ra["outfits"][0]["look_id"], "look_b": rb["outfits"][0]["look_id"]})
    strip = lambda o: {k: o[k] for k in ("look_id", "items", "title")}  # noqa: E731 - blind: no scores, no algorithm
    return {"id": aid, "a": strip(ra["outfits"][0]), "b": strip(rb["outfits"][0]), "weather": ra["weather"]}


def arena_vote(arena_id: int, winner: str) -> dict:
    row = db.one("SELECT * FROM arena WHERE id=?", (arena_id,))
    if not row:
        raise NotFound("Comparison not found")
    if winner not in ("a", "b", "tie"):
        raise AppError("winner must be a, b or tie", code="invalid_vote")
    db.update("arena", arena_id, {"winner": winner})
    from backend.services import jobs
    jobs.enqueue("train_preference")
    return {"id": arena_id, "winner": winner, "a": recommend.ALGORITHMS[row["algo_a"]],
            "b": recommend.ALGORITHMS[row["algo_b"]], "algo_a": row["algo_a"], "algo_b": row["algo_b"]}


def leaderboard() -> dict:
    rows = db.query("SELECT * FROM arena WHERE winner IS NOT NULL ORDER BY id")
    elo = {a: 1000.0 for a in recommend.ALGORITHMS}
    stats = {a: {"wins": 0, "losses": 0, "ties": 0} for a in recommend.ALGORITHMS}
    for r in rows:
        a, b = r["algo_a"], r["algo_b"]
        if a not in elo or b not in elo:
            continue
        sa = {"a": 1.0, "b": 0.0, "tie": 0.5}[r["winner"]]
        ea = 1 / (1 + 10 ** ((elo[b] - elo[a]) / 400))
        elo[a] += 24 * (sa - ea)
        elo[b] += 24 * ((1 - sa) - (1 - ea))
        if sa == 1:
            stats[a]["wins"] += 1
            stats[b]["losses"] += 1
        elif sa == 0:
            stats[b]["wins"] += 1
            stats[a]["losses"] += 1
        else:
            stats[a]["ties"] += 1
            stats[b]["ties"] += 1
    board = []
    for a, label in recommend.ALGORITHMS.items():
        st = stats[a]
        n = st["wins"] + st["losses"] + st["ties"]
        board.append({"algorithm": a, "label": label, "elo": round(elo[a]), "games": n,
                      "win_rate": round((st["wins"] + 0.5 * st["ties"]) / n, 3) if n else None, **st})
    board.sort(key=lambda r: (-r["elo"], r["algorithm"]))
    return {"votes": len(rows), "board": board}


def _positive_looks() -> list[list[int]]:
    rows = db.query("SELECT item_ids, status, saved FROM looks WHERE source <> 'distill'")
    return [r["item_ids"] for r in rows if (r["status"] in POSITIVE or r["saved"]) and r["item_ids"]]


def _votes() -> list[tuple[list[int], list[int]]]:
    out = []
    for a in db.query("SELECT * FROM arena WHERE winner IN ('a','b')"):
        la = db.one("SELECT item_ids FROM looks WHERE id=?", (a["look_a"],))
        lb = db.one("SELECT item_ids FROM looks WHERE id=?", (a["look_b"],))
        if la and lb:
            out.append((la["item_ids"], lb["item_ids"]) if a["winner"] == "a" else (lb["item_ids"], la["item_ids"]))
    return out


def evaluate(weights: dict | None = None, ablate: bool = True) -> dict:
    s = get_settings()
    base_w = weights or vars(s.recommend.weights)
    pos = _positive_looks()
    neg = [r["item_ids"] for r in db.query("SELECT item_ids FROM looks WHERE status='disliked'") if r["item_ids"]]
    votes = _votes()

    def run(w, label):
        engine, _ = recommend.build("casual", "", weights=w, use_weather=False)
        return {"label": label, "weights": engine.w, "fitb": M.fitb(engine, pos),
                "compat": M.compat_auc(engine, pos, neg), "votes": M.vote_agreement(engine, votes)}

    result = {"current": run(base_w, "Current weights")}
    if ablate:
        result["ablations"] = [run({**base_w, k: 0.0}, f"Without {k}") for k in base_w]
    since = (datetime.now() - timedelta(days=60)).isoformat()
    sets: dict = {}
    for lk in db.query("SELECT request_id, item_ids FROM looks WHERE source='recommendation' AND created_at>=?",
                       (since,)):
        sets.setdefault(lk["request_id"], []).append(lk["item_ids"] or [])
    active = db.scalar("SELECT COUNT(*) FROM items WHERE status='ready' AND active=1") or 0
    worn30 = {i for r in db.query("SELECT item_ids FROM looks WHERE status='worn' AND worn_at>=?",
                                  ((datetime.now() - timedelta(days=30)).isoformat(),)) for i in (r["item_ids"] or [])}
    result["catalog"] = {"requests": len(sets), "diversity": M.intra_list_diversity(list(sets.values())),
                         "coverage": M.coverage(list(sets.values()), active),
                         "utilization_30d": round(len(worn30) / active, 3) if active else None,
                         "positive_looks": len(pos), "disliked_looks": len(neg), "votes": len(votes)}
    return result


def set_weights(weights: dict) -> dict:
    clean = {k: max(0.0, float(weights.get(k, 0))) for k in ("compatibility", "context", "preference", "availability")}
    if sum(clean.values()) <= 0:
        raise AppError("At least one weight must be above zero", code="invalid_weights")
    save_runtime({"recommend.weights": clean})
    return clean
