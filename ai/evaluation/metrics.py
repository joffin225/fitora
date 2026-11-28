"""Offline evaluation on YOUR data (spec §9): fill-in-the-blank, compatibility AUC, agreement with your votes,
diversity and wardrobe coverage. Small personal datasets give noisy numbers; counts are always reported."""
from __future__ import annotations

import random

import numpy as np

from ai.compat.model import auc


def fitb(engine, looks: list[list[int]], slots=("top", "bottom", "footwear")) -> dict:
    """Hide one piece of each positive look; rank every wardrobe item of that slot. Hit@1, Hit@3, MRR."""
    ranks = []
    for ids in looks:
        items = [engine.wr.items[i] for i in ids if i in engine.wr.items]
        for it in items:
            if it["category"] not in slots:
                continue
            cands = engine.wr.slot(it["category"])
            if len(cands) < 2:
                continue
            scored = []
            for c in cands:
                combo = [c if x["id"] == it["id"] else x for x in items]
                scored.append((engine.score(combo)["final"], c["id"]))
            scored.sort(reverse=True)
            ranks.append(1 + [cid for _, cid in scored].index(it["id"]))
    if not ranks:
        return {"n": 0}
    r = np.array(ranks)
    return {"n": len(r), "hit@1": round(float(np.mean(r == 1)), 3), "hit@3": round(float(np.mean(r <= 3)), 3),
            "mrr": round(float(np.mean(1 / r)), 3)}


def compat_auc(engine, pos: list[list[int]], neg: list[list[int]], seed: int = 0) -> dict:
    """Compatibility score: do positive looks score above negatives (disliked + category-preserving swaps)?"""
    rng = random.Random(seed)
    negs = list(neg)
    for ids in pos:
        items = [engine.wr.items[i] for i in ids if i in engine.wr.items]
        if not items:
            continue
        k = rng.randrange(len(items))
        pool = [c for c in engine.wr.slot(items[k]["category"]) if c["id"] not in ids]
        if pool:
            swap = list(ids)
            swap[k] = rng.choice(pool)["id"]
            negs.append(swap)

    def sc(ids):
        items = [engine.wr.items[i] for i in ids if i in engine.wr.items]
        learned = engine._learned_batch([items])[0] if items else None
        return engine.score(items, learned)["compatibility"] if items else 0.0

    s = [sc(p) for p in pos] + [sc(n) for n in negs]
    y = [1] * len(pos) + [0] * len(negs)
    a = auc(s, y)
    return {"n_pos": len(pos), "n_neg": len(negs), "auc": None if a != a else round(a, 3)}


def vote_agreement(engine, votes: list[tuple[list[int], list[int]]]) -> dict:
    """Share of your Lab votes where the current scoring ranks your winner above the loser."""
    if not votes:
        return {"n": 0}
    hits = 0
    for win, lose in votes:
        wi = [engine.wr.items[i] for i in win if i in engine.wr.items]
        li = [engine.wr.items[i] for i in lose if i in engine.wr.items]
        if wi and li and engine.score(wi)["final"] > engine.score(li)["final"]:
            hits += 1
    return {"n": len(votes), "agreement": round(hits / len(votes), 3)}


def intra_list_diversity(result_sets: list[list[list[int]]]) -> float | None:
    vals = []
    for rs in result_sets:
        for a in range(len(rs)):
            for b in range(a + 1, len(rs)):
                sa, sb = set(rs[a]), set(rs[b])
                vals.append(1 - len(sa & sb) / max(len(sa | sb), 1))
    return round(float(np.mean(vals)), 3) if vals else None


def coverage(result_sets: list[list[list[int]]], n_active: int) -> float | None:
    seen = {i for rs in result_sets for look in rs for i in look}
    return round(len(seen) / n_active, 3) if n_active else None
