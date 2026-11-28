"""Fitora's hybrid outfit ranker (pure Python/numpy; no database, no LLM).

Pipeline for one request:
  1. Candidate retrieval   per slot: dress-code fit + occasion tags + season/weather + semantic match between the
                           request text and the item image (shared fashion embedding space) + availability.
  2. Outfit assembly       every top × bottom × footwear in the shortlist (+ outerwear when it helps / is needed,
                           + a belt when the look calls for one). Hundreds of combinations, scored exhaustively.
  3. Hybrid scoring        S = w1·compatibility + w2·context + w3·preference + w4·availability
                           compatibility = zero-shot (colour, formality, pattern, style) blended with the learned
                           compatibility model when one is trained and validated.
  4. Diversity             MMR re-ranking so the 3 results are genuinely different looks.
  5. Explanation           built from the signals that produced the score (never written after the fact).
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from ai.compat import rules
from ai.compat.colors import hsl, lookup
from ai.ranking.preference import PreferenceModel, explicit_score, features

OCCASION_FORMALITY = {"office": 4, "formal": 5, "date": 3, "party": 3, "casual": 2, "travel": 2, "ethnic": 3,
                      "sport": 1, "lounge": 1}
SLOT_WEIGHT = {"top": 0.35, "bottom": 0.30, "footwear": 0.25, "outerwear": 0.10}
DEFAULT_WEIGHTS = {"compatibility": 0.40, "context": 0.30, "preference": 0.20, "availability": 0.10}
DEFAULT_SHORTLIST = {"top": 12, "bottom": 10, "footwear": 6, "outerwear": 4, "accessory": 4}
BELT_BOTTOMS = ("trouser", "chino", "jean", "pant", "cargo")
OPEN_SHOES = ("sandal", "slide", "flip", "slipper")
LAYER_MARGIN = 0.015


@dataclass
class Context:
    occasion: str = "casual"
    text: str = ""
    weather: dict | None = None
    now: datetime = field(default_factory=datetime.now)

    @property
    def target(self) -> int:
        return OCCASION_FORMALITY.get(self.occasion, 3)

    @property
    def rain(self) -> bool:
        return bool(self.weather) and (self.weather.get("rain_chance") or 0) >= 60

    @property
    def hot(self) -> bool:
        return bool(self.weather) and (self.weather.get("max_c") or 0) >= 31

    @property
    def cold(self) -> bool:
        return bool(self.weather) and (self.weather.get("max_c") or 99) <= 18

    @property
    def season(self) -> str | None:
        if self.rain:
            return "monsoon"
        if self.hot or (self.weather and self.weather.get("max_c", 0) >= 28):
            return "summer"
        if self.cold:
            return "winter"
        return None


@dataclass
class Wardrobe:
    items: dict[int, dict]
    vecs: dict[int, np.ndarray] = field(default_factory=dict)
    styles: dict[int, dict] = field(default_factory=dict)

    def slot(self, cat: str) -> list[dict]:
        return [i for i in self.items.values() if i.get("category") == cat and i.get("active", 1)]

    @property
    def dim(self) -> int:
        return int(next(iter(self.vecs.values())).shape[0]) if self.vecs else 0


class Engine:
    def __init__(self, wardrobe: Wardrobe, ctx: Context, *, weights: dict | None = None,
                 query_vec: np.ndarray | None = None, compat_model=None, compat_meta: dict | None = None,
                 preference: PreferenceModel | None = None, profile: dict | None = None,
                 shortlist: dict | None = None, use_embeddings: bool = True):
        self.w = {**DEFAULT_WEIGHTS, **(weights or {})}
        total = sum(self.w.values()) or 1.0
        self.w = {k: v / total for k, v in self.w.items()}
        self.wr, self.ctx = wardrobe, ctx
        self.use_emb = use_embeddings and bool(wardrobe.vecs)
        self.q = query_vec if self.use_emb else None
        self.compat_model = compat_model if self.use_emb else None
        self.compat_meta = compat_meta or {}
        self.pref = preference
        self.profile = profile or {}
        self.k = {**DEFAULT_SHORTLIST, **(shortlist or {})}
        self._ictx: dict[int, tuple[float, list[str]]] = {}
        self._sem = self._semantic_scores()

    # ------------------------------------------------------------------ item-level signals
    def _semantic_scores(self) -> dict[int, float]:
        """Request text ↔ item image similarity, min-max normalised within each slot."""
        if self.q is None:
            return {}
        out = {}
        for cat in self.k:
            ids = [i["id"] for i in self.wr.slot(cat) if i["id"] in self.wr.vecs]
            if not ids:
                continue
            s = np.array([float(self.wr.vecs[i] @ self.q) for i in ids])
            lo, hi = s.min(), s.max()
            for i, v in zip(ids, s):
                out[i] = float((v - lo) / (hi - lo)) if hi > lo else 0.5
        return out

    def item_context(self, it: dict) -> tuple[float, list[str]]:
        if it["id"] in self._ictx:
            return self._ictx[it["id"]]
        c, notes = self.ctx, []
        f = int(it.get("formality") or 3)
        fit = 1 - min(abs(f - c.target), 3) / 3
        occ = 1.0 if c.occasion in (it.get("occasions") or []) else 0.3
        seasons = it.get("seasons") or []
        sea = 1.0 if (not c.season or c.season in seasons or "all-season" in seasons) else 0.4
        sem = self._sem.get(it["id"], 0.5)
        s = 0.45 * fit + 0.2 * occ + 0.15 * sea + (0.2 * sem if self.q is not None else 0.2 * occ)
        cat, sub = it.get("category"), (it.get("subtype") or "").lower()
        mat = (it.get("material") or "").lower()
        if c.rain:
            if cat == "bottom" and hsl(it.get("primary_color") or "grey")[2] > 0.75:
                s -= 0.25
                notes.append("light bottoms on a rainy day")
            if cat == "footwear" and (any(w in sub for w in OPEN_SHOES) or "suede" in mat):
                s -= 0.3
                notes.append("open or suede shoes in the rain")
        warm = bool(c.weather) and (c.weather.get("max_c") or 0) >= 27
        if cat == "outerwear" and warm and not (sub == "blazer" and c.target >= 4):
            s -= 0.4 if c.hot else 0.25
            if c.hot:
                notes.append("a layer in the heat")
        if c.hot:
            if any(w in mat for w in ("wool", "fleece", "knit")):
                s -= 0.3
        if c.cold:
            if cat == "outerwear":
                s += 0.2
            if "short" in sub or any(w in sub for w in OPEN_SHOES):
                s -= 0.4
                notes.append("too light for the cold")
        self._ictx[it["id"]] = (max(0.0, min(1.0, s)), notes)
        return self._ictx[it["id"]]

    def availability(self, it: dict) -> float:
        if not it.get("active", 1):
            return 0.0
        d = days_since(it.get("last_worn"), self.ctx.now)
        fresh = 1.0 if d is None else {0: 0.05, 1: 0.3, 2: 0.55, 3: 0.8}.get(d, 1.0)
        return fresh

    # ------------------------------------------------------------------ retrieval
    def shortlist(self, anchor: dict | None = None, exclude: set[int] | None = None) -> dict[str, list[dict]]:
        exclude = exclude or set()
        out = {}
        for cat, k in self.k.items():
            pool = [i for i in self.wr.slot(cat) if i["id"] not in exclude] or self.wr.slot(cat)
            pool.sort(key=lambda i: self.item_context(i)[0] * 0.8 + self.availability(i) * 0.2, reverse=True)
            out[cat] = pool[:k]
        if anchor:
            out[anchor["category"]] = [anchor]
        return out

    # ------------------------------------------------------------------ outfit scoring
    def _styles(self, items):
        return [self.wr.styles.get(i["id"], {}) for i in items] if self.use_emb else []

    def score(self, items: list[dict], learned: float | None = None) -> dict:
        core = [i for i in items if i.get("category") != "accessory"]
        zs, parts = rules.zero_shot_compat(core, self._styles(core))
        if not self.use_emb:  # rules-only: drop the embedding-based style term
            zs = (zs - 0.25 * parts["style"]["score"]) / 0.75
        compat = zs if learned is None else 0.5 * zs + 0.5 * learned
        ctx_num = ctx_den = 0.0
        for i in core:
            w = SLOT_WEIGHT.get(i["category"], 0.1)
            ctx_num += w * self.item_context(i)[0]
            ctx_den += w
        context = ctx_num / max(ctx_den, 1e-6)
        has_layer = any(i["category"] == "outerwear" for i in items)
        if self.ctx.cold and not has_layer:
            context -= 0.15
        avail = float(np.mean([self.availability(i) for i in core])) if core else 0.0
        pref_raw, pref_notes = explicit_score(items, self.profile, self._styles(core))
        if self.pref is not None and self.pref.n_pairs:
            phi = features(items, self.wr.vecs if self.use_emb else {}, self.pref.dim if self.use_emb else 0)
            if phi.shape[0] == self.pref.w.shape[0]:
                pref_raw += 0.5 * float(np.tanh(self.pref.raw(phi)))
        preference = max(0.0, min(1.0, 0.5 + pref_raw))
        final = (self.w["compatibility"] * compat + self.w["context"] * max(0.0, context)
                 + self.w["preference"] * preference + self.w["availability"] * avail)
        return {"final": round(final, 4), "compatibility": round(compat, 4), "context": round(max(0, context), 4),
                "preference": round(preference, 4), "availability": round(avail, 4),
                "zero_shot": round(zs, 4), "learned": None if learned is None else round(learned, 4),
                "parts": parts, "pref_notes": pref_notes}

    def _learned_batch(self, combos: list[list[dict]]) -> list[float | None]:
        if self.compat_model is None:
            return [None] * len(combos)
        from ai.compat.model import Outfit, predict

        ok = [all(i["id"] in self.wr.vecs for i in c) for c in combos]
        outs = [Outfit([self.wr.vecs[i["id"]] for i in c], [i["category"] for i in c]) for c, g in zip(combos, ok) if g]
        preds = iter(predict(self.compat_model, outs, self.wr.dim))
        return [next(preds) if g else None for g in ok]

    # ------------------------------------------------------------------ assembly
    def assemble(self, anchor: dict | None = None, exclude: set[int] | None = None, limit: int = 60) -> list[dict]:
        sl = self.shortlist(anchor, exclude)
        if not (sl.get("top") and sl.get("bottom") and sl.get("footwear")):
            return []
        combos = [list(c) for c in itertools.product(sl["top"], sl["bottom"], sl["footwear"])]
        learned = self._learned_batch(combos)
        scored = [(self.score(c, l), c) for c, l in zip(combos, learned)]
        scored.sort(key=lambda x: x[0]["final"], reverse=True)
        best = scored[: max(limit, 30)]
        # optional layer: keep it when it raises the score or the weather needs one
        layers = sl.get("outerwear") or []
        upgraded = []
        for s, c in best:
            options = [(s, c)]
            for lay in layers:
                cc = c + [lay]
                options.append((self.score(cc, self._learned_batch([cc])[0]), cc))
            best_opt = max(options, key=lambda x: x[0]["final"])
            # a layer has to earn its place (or be needed for the cold)
            if best_opt[1] is not c and best_opt[0]["final"] - s["final"] < LAYER_MARGIN and not self.ctx.cold:
                best_opt = (s, c)
            upgraded.append(best_opt)
        # a belt when the bottoms have loops and the look is smart enough
        belts = sl.get("accessory") or []
        belts = [b for b in belts if "belt" in (b.get("subtype") or "").lower()]
        results = []
        for s, c in upgraded:
            bottom = next(i for i in c if i["category"] == "bottom")
            if belts and any(w in (bottom.get("subtype") or "").lower() for w in BELT_BOTTOMS) \
                    and np.mean([int(i.get("formality") or 3) for i in c]) >= 2.8:
                shoe = next(i for i in c if i["category"] == "footwear")
                belt = min(belts, key=lambda b: _color_gap(b, shoe))
                c = c + [belt]
                s = self.score(c, s.get("learned"))
            results.append({"item_ids": [i["id"] for i in c], "items": c, "scores": s})
        results.sort(key=lambda r: r["scores"]["final"], reverse=True)
        return results[:limit]

    # ------------------------------------------------------------------ diversity (MMR)
    def _outfit_sim(self, a: dict, b: dict) -> float:
        sa, sb = set(a["item_ids"]), set(b["item_ids"])
        jac = len(sa & sb) / max(len(sa | sb), 1)
        if self.use_emb:
            va = [self.wr.vecs[i] for i in a["item_ids"] if i in self.wr.vecs]
            vb = [self.wr.vecs[i] for i in b["item_ids"] if i in self.wr.vecs]
            if va and vb:
                ma, mb = np.mean(va, 0), np.mean(vb, 0)
                cos = float(ma @ mb / (np.linalg.norm(ma) * np.linalg.norm(mb) + 1e-8))
                return 0.6 * jac + 0.4 * max(0.0, cos)
        return jac

    def diversify(self, cands: list[dict], k: int = 3, lam: float = 0.72) -> list[dict]:
        chosen: list[dict] = []
        pool = list(cands)
        while pool and len(chosen) < k:
            def mmr(c):
                sim = max((self._outfit_sim(c, s) for s in chosen), default=0.0)
                return lam * c["scores"]["final"] - (1 - lam) * sim
            nxt = max(pool, key=mmr)
            # never repeat the same top, so the options feel different
            if any(nxt["item_ids"][0] == s["item_ids"][0] for s in chosen) and len(pool) > 1:
                pool.remove(nxt)
                continue
            chosen.append(nxt)
            pool.remove(nxt)
        # MMR decides WHICH looks; show them best-first
        return sorted(chosen, key=lambda o: o["scores"]["final"], reverse=True)

    # ------------------------------------------------------------------ explanation (from the actual signals)
    def explain(self, outfit: dict) -> dict:
        s, items = outfit["scores"], outfit["items"]
        reasons = []
        parts = s["parts"]
        reasons.append(_reason("compatibility", parts["color"]["why"], parts["color"]["score"]))
        if parts["formality"]["why"]:
            reasons.append(_reason("compatibility", parts["formality"]["why"], parts["formality"]["score"]))
        if parts["pattern"]["score"] < 0.6 or "statement" in parts["pattern"]["why"]:
            reasons.append(_reason("compatibility", parts["pattern"]["why"], parts["pattern"]["score"]))
        if self.use_emb and parts["style"]["why"]:
            reasons.append(_reason("compatibility", parts["style"]["why"], parts["style"]["score"]))
        if s.get("learned") is not None:
            reasons.append(_reason("compatibility", f"Learned compatibility model: {s['learned']:.2f}", s["learned"]))
        core = [i for i in items if i["category"] in SLOT_WEIGHT]
        avg_f = np.mean([int(i.get("formality") or 3) for i in core])
        reasons.append(_reason("context", f"Formality {avg_f:.1f} for {self.ctx.occasion} (target {self.ctx.target})",
                               1 - min(abs(avg_f - self.ctx.target), 3) / 3))
        if self.ctx.text and self.q is not None:
            top_sem = max((self._sem.get(i["id"], 0) for i in core), default=0)
            if top_sem >= 0.7:
                reasons.append(_reason("context", f"Matches “{self.ctx.text.strip()[:48]}”", top_sem))
        notes = [n for i in core for n in self.item_context(i)[1]]
        w = self.ctx.weather
        if w and not notes:
            if self.ctx.rain:
                reasons.append(_reason("context", f"Rain-ready for {w.get('rain_chance')}% chance of rain", 0.8))
            elif self.ctx.hot:
                reasons.append(_reason("context", f"Light enough for {w.get('max_c'):.0f}°C", 0.8))
        for n in dict.fromkeys(notes):
            reasons.append(_reason("context", f"Watch out: {n}", 0.2))
        worn = [(i, days_since(i.get("last_worn"), self.ctx.now)) for i in core]
        recent = [(i, d) for i, d in worn if d is not None and d < 4]
        if recent:
            i, d = recent[0]
            reasons.append(_reason("availability", f"{i.get('name')} worn {d} day(s) ago", 0.3))
        else:
            reasons.append(_reason("availability", "Nothing here worn in the last 4 days", 0.9))
        for n in s.get("pref_notes", []):
            reasons.append(_reason("preference", n, 0.2 if "avoid" in n else 0.8))
        if self.pref is not None and self.pref.n_pairs and s["preference"] >= 0.62:
            reasons.append(_reason("preference", "Close to looks you've liked", s["preference"]))
        elif self.pref is not None and self.pref.n_pairs and s["preference"] <= 0.38:
            reasons.append(_reason("preference", "Less like your usual picks", s["preference"]))
        return {"title": title_for(items), "reasons": reasons}

    # ------------------------------------------------------------------ item replacement
    def alternatives(self, item_ids: list[int], slot_item_id: int, k: int = 5) -> list[dict]:
        items = [self.wr.items[i] for i in item_ids if i in self.wr.items]
        target = self.wr.items[slot_item_id]
        base = self.score(items, self._learned_batch([items])[0])["final"]
        out = []
        for cand in self.wr.slot(target["category"]):
            if cand["id"] in item_ids:
                continue
            combo = [cand if i["id"] == slot_item_id else i for i in items]
            sc = self.score(combo, self._learned_batch([combo])[0])
            out.append({"item": cand, "scores": sc, "delta": round(sc["final"] - base, 4),
                        "item_ids": [i["id"] for i in combo]})
        out.sort(key=lambda r: r["scores"]["final"], reverse=True)
        return out[:k]


def days_since(ts: str | None, now: datetime) -> int | None:
    if not ts:
        return None
    try:
        return max(0, (now - datetime.fromisoformat(str(ts).replace("Z", ""))).days)
    except ValueError:
        return None


def _color_gap(a: dict, b: dict) -> float:
    ha, hb = hsl(a.get("primary_color") or "brown"), hsl(b.get("primary_color") or "brown")
    return abs(ha[2] - hb[2]) + (0 if lookup(a.get("primary_color"))[0] == lookup(b.get("primary_color"))[0] else 0.2)


def _reason(signal: str, text: str, score: float) -> dict:
    tone = "good" if score >= 0.7 else "warn" if score < 0.45 else "neutral"
    return {"signal": signal, "text": text, "tone": tone}


def title_for(items: list[dict]) -> str:
    def short(i):
        sub = (i.get("subtype") or i.get("category") or "").split()[-1]
        return f"{lookup(i.get('primary_color'))[0]} {sub}".strip()
    core = [i for i in items if i.get("category") in ("top", "bottom")]
    return " · ".join(short(i) for i in core).capitalize() or "Outfit"


# ---------------------------------------------------------------------- baselines for the Algorithm Lab
def similarity_baseline(engine: Engine, k: int = 3) -> list[dict]:
    """Deliberately naive: pair pieces that LOOK alike (visual similarity). Shows why similarity ≠ compatibility."""
    sl = engine.shortlist()
    if not (sl["top"] and sl["bottom"] and sl["footwear"]) or not engine.use_emb:
        return []
    v = engine.wr.vecs
    out = []
    for top in sl["top"][:k]:
        if top["id"] not in v:
            continue
        bottom = max((b for b in sl["bottom"] if b["id"] in v), key=lambda b: float(v[b["id"]] @ v[top["id"]]),
                     default=None)
        if not bottom:
            continue
        shoe = max((s for s in sl["footwear"] if s["id"] in v),
                   key=lambda s: float(v[s["id"]] @ (v[top["id"]] + v[bottom["id"]])), default=None)
        if not shoe:
            continue
        items = [top, bottom, shoe]
        sc = engine.score(items)
        sim = float(np.mean([v[a["id"]] @ v[b["id"]] for a, b in itertools.combinations(items, 2)]))
        sc["similarity"] = round(sim, 4)
        out.append({"item_ids": [i["id"] for i in items], "items": items, "scores": sc})
    return out
