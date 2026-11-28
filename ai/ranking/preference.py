"""Personal preference: explicit settings + a BPR (Bayesian Personalized Ranking) model learned from your feedback.

Outfit features φ(o) = [mean item embedding | colour bag | pattern bag | type bag]. BPR learns w so that
w·φ(preferred) > w·φ(other) for every pair we observe: liked/worn/saved vs disliked/skipped looks from the same
request, a replacement you chose vs the item it replaced, and the winner vs loser of an Algorithm Lab vote.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from ai.compat.colors import PALETTE, lookup

COLOR_KEYS = sorted(PALETTE)
PATTERNS = ["solid", "checked", "striped", "printed", "graphic", "dotted", "textured"]
TYPE_BUCKETS = 32


def _type_bucket(subtype: str) -> int:
    return int(hashlib.md5((subtype or "").lower().encode()).hexdigest()[:6], 16) % TYPE_BUCKETS


def features(items: list[dict], vecs: dict[int, np.ndarray], dim: int) -> np.ndarray:
    v = np.zeros(dim, np.float32)
    got = [vecs[i["id"]] for i in items if i["id"] in vecs]
    if got and dim:
        v = np.mean(got, axis=0).astype(np.float32)
    colors = np.zeros(len(COLOR_KEYS), np.float32)
    pats = np.zeros(len(PATTERNS), np.float32)
    types = np.zeros(TYPE_BUCKETS, np.float32)
    for i in items:
        colors[COLOR_KEYS.index(lookup(i.get("primary_color"))[0])] += 1
        p = (i.get("pattern") or "solid").lower()
        pats[next((k for k, name in enumerate(PATTERNS) if name in p), 0)] += 1
        types[_type_bucket(i.get("subtype"))] += 1
    n = max(len(items), 1)
    return np.concatenate([v, colors / n, pats / n, types / n])


class PreferenceModel:
    def __init__(self, dim: int, w: np.ndarray | None = None, n_pairs: int = 0, embedder: str = ""):
        self.dim, self.embedder, self.n_pairs = dim, embedder, n_pairs
        size = dim + len(COLOR_KEYS) + len(PATTERNS) + TYPE_BUCKETS
        self.w = w if w is not None and w.shape[0] == size else np.zeros(size, np.float32)

    def raw(self, phi: np.ndarray) -> float:
        return float(self.w @ phi)

    def fit(self, pairs: list[tuple[np.ndarray, np.ndarray]], epochs: int = 300, lr: float = 0.05,
            reg: float = 0.01, seed: int = 0) -> dict:
        if not pairs:
            return {"pairs": 0}
        rng = np.random.default_rng(seed)
        diffs = np.stack([p - n for p, n in pairs]).astype(np.float32)
        w = np.zeros(diffs.shape[1], np.float32)
        for _ in range(epochs):
            for k in rng.permutation(len(diffs)):
                x = diffs[k]
                g = 1.0 / (1.0 + np.exp(w @ x))          # d/dw log σ(w·x) = (1-σ)·x
                w += lr * (g * x - reg * w)
        self.w, self.n_pairs = w, len(pairs)
        acc = float(np.mean(diffs @ w > 0))
        return {"pairs": len(pairs), "train_pair_accuracy": round(acc, 3)}

    def save(self, path: Path) -> None:
        np.save(path.with_suffix(".npy"), self.w)
        path.with_suffix(".json").write_text(json.dumps({"dim": self.dim, "n_pairs": self.n_pairs,
                                                         "embedder": self.embedder}))

    @classmethod
    def load(cls, path: Path, dim: int, embedder: str) -> "PreferenceModel":
        try:
            meta = json.loads(path.with_suffix(".json").read_text())
            if meta.get("embedder") != embedder or meta.get("dim") != dim:
                return cls(dim, embedder=embedder)
            return cls(dim, np.load(path.with_suffix(".npy")), meta.get("n_pairs", 0), embedder)
        except (OSError, ValueError):
            return cls(dim, embedder=embedder)


def explicit_score(items: list[dict], profile: dict, styles: list[dict]) -> tuple[float, list[str]]:
    """Profile preferences: favourite / avoided colours, flattering colours from the style analysis, styles."""
    notes, s = [], 0.0
    fav = {lookup(c)[0] for c in (profile.get("favorite_colors") or [])}
    avoid = {lookup(c)[0] for c in (profile.get("avoid_colors") or [])}
    flatter = {lookup(c)[0] for c in ((profile.get("analysis") or {}).get("flattering_colors") or [])}
    cols = [lookup(i.get("primary_color"))[0] for i in items if i.get("category") in ("top", "bottom", "outerwear")]
    hits = [c for c in cols if c in fav]
    if hits:
        s += min(0.1 * len(hits), 0.2)
        notes.append(f"Uses your favourite {hits[0]}")
    bad = [c for c in cols if c in avoid]
    if bad:
        s -= 0.25 * len(bad)
        notes.append(f"Includes {bad[0]}, which you prefer to avoid")
    fl = [c for c in cols if c in flatter]
    if fl:
        s += 0.05
        notes.append(f"{fl[0].title()} flatters your colouring")
    liked_styles = set(profile.get("styles") or [])
    if liked_styles and styles:
        top_styles = {max(st, key=st.get) for st in styles if st}
        if top_styles & liked_styles:
            s += 0.05
    return s, notes
