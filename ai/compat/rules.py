"""Knowledge-based compatibility signals (no training needed). Each returns (score 0..1, reason)."""
from __future__ import annotations

import numpy as np

from ai.compat.colors import harmony

BOLD_PATTERNS = {"checked", "striped", "printed", "graphic", "dotted", "floral", "geometric", "plaid", "camouflage",
                 "paisley", "animal", "zebra", "abstract"}


def color_score(items: list[dict]) -> tuple[float, str]:
    return harmony([i.get("primary_color") for i in items if i.get("category") != "accessory"])


def formality_score(items: list[dict]) -> tuple[float, str]:
    f = [int(i.get("formality") or 3) for i in items if i.get("category") in ("top", "bottom", "footwear", "outerwear")]
    if not f:
        return 0.6, ""
    spread = max(f) - min(f)
    score = {0: 1.0, 1: 0.88, 2: 0.6, 3: 0.3}.get(spread, 0.15)
    why = (f"Consistent formality ({min(f)}/5)" if spread == 0 else
           f"Formality {min(f)}–{max(f)} works together" if spread == 1 else f"Formality mismatch ({min(f)} vs {max(f)})")
    return score, why


def _bold(i: dict) -> bool:
    p = (i.get("pattern") or "solid").lower()
    return any(b in p for b in BOLD_PATTERNS)


def pattern_score(items: list[dict]) -> tuple[float, str]:
    bold = [i for i in items if i.get("category") in ("top", "bottom", "outerwear") and _bold(i)]
    if not bold:
        return 0.9, "Clean solids"
    if len(bold) == 1:
        return 1.0, f"One statement pattern ({bold[0].get('pattern')})"
    return (0.45 if len(bold) == 2 else 0.2), "Competing patterns"


def bhattacharyya(p: dict, q: dict) -> float:
    keys = set(p) | set(q)
    return float(sum(np.sqrt(max(p.get(k, 0.0), 0) * max(q.get(k, 0.0), 0)) for k in keys))


def style_score(styles: list[dict]) -> tuple[float, str]:
    """Do the pieces belong to the same style family? (zero-shot style distributions from the embedder)."""
    styles = [s for s in styles if s]
    if len(styles) < 2:
        return 0.6, ""
    pairs = [bhattacharyya(a, b) for k, a in enumerate(styles) for b in styles[k + 1:]]
    score = float(np.mean(pairs))
    mean = {k: np.mean([s.get(k, 0) for s in styles]) for k in styles[0]}
    top = max(mean, key=mean.get).replace("_", " ")
    return round(score, 3), (f"All pieces read as {top}" if score >= 0.75 else f"Mixed styles (mostly {top})")


ZERO_SHOT_WEIGHTS = {"color": 0.35, "formality": 0.25, "pattern": 0.15, "style": 0.25}


def zero_shot_compat(items: list[dict], styles: list[dict]) -> tuple[float, dict]:
    parts = {"color": color_score(items), "formality": formality_score(items), "pattern": pattern_score(items),
             "style": style_score(styles)}
    score = sum(ZERO_SHOT_WEIGHTS[k] * v[0] for k, v in parts.items())
    return round(score, 4), {k: {"score": round(v[0], 3), "why": v[1]} for k, v in parts.items()}
