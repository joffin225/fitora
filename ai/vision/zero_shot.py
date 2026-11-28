"""Zero-shot fashion understanding with an image-text embedder (no training, no LLM).

* style_distribution: how strongly an item reads as each style family (used for style coherence).
* zero_shot_tags:     an instant tagger (category, type, colour, pattern, formality) for machines without an LLM,
                      and a second opinion that flags disagreements with the LLM's tags for human review.
"""
from __future__ import annotations

import numpy as np

from ai.vision.embedders import Embedder, text_vectors

STYLES = {
    "formal": "formal business attire",
    "smart_casual": "smart casual outfit",
    "casual": "casual everyday wear",
    "athleisure": "sporty athleisure",
    "streetwear": "streetwear",
    "ethnic": "traditional Indian ethnic wear",
    "party": "party wear",
    "lounge": "loungewear",
}

CATEGORIES = {
    "top": "a shirt or t-shirt or polo top", "bottom": "trousers or jeans or shorts or joggers",
    "footwear": "shoes or sneakers or sandals", "outerwear": "a jacket or blazer or hoodie",
    "accessory": "a belt or accessory",
}
SUBTYPES = {
    "top": ["formal shirt", "casual shirt", "t-shirt", "polo shirt", "sweatshirt", "kurta"],
    "bottom": ["formal trousers", "chinos", "jeans", "shorts", "joggers", "cargo pants", "dhoti"],
    "footwear": ["sneakers", "loafers", "formal leather shoes", "sandals", "slides", "boots"],
    "outerwear": ["blazer", "denim jacket", "hoodie", "bomber jacket", "coat"],
    "accessory": ["belt", "watch", "cap", "bag", "tie"],
}
COLORS = ["white", "off-white", "black", "grey", "charcoal", "navy", "blue", "light blue", "beige", "cream", "khaki",
          "tan", "brown", "olive", "green", "maroon", "burgundy", "red", "pink", "lavender", "purple", "yellow",
          "mustard", "orange", "teal"]
PATTERNS = ["solid", "checked", "striped", "printed", "graphic", "dotted", "textured"]
FORMALITY = {1: "loungewear or flip-flops", 2: "casual clothing", 3: "smart casual clothing",
             4: "business formal clothing", 5: "black tie formal wear"}
OCCASION_BY_SUBTYPE = {
    "formal shirt": ["office", "formal", "date"], "casual shirt": ["casual", "date", "party"],
    "t-shirt": ["casual", "travel", "lounge"], "polo shirt": ["casual", "office", "travel"],
    "sweatshirt": ["casual", "lounge", "travel"], "kurta": ["ethnic", "party"],
    "formal trousers": ["office", "formal"], "chinos": ["office", "casual", "date"], "jeans": ["casual", "date", "party"],
    "shorts": ["casual", "lounge", "sport"], "joggers": ["lounge", "sport", "travel"], "cargo pants": ["casual", "travel"],
    "dhoti": ["ethnic"], "sneakers": ["casual", "travel", "date"], "loafers": ["office", "date", "party"],
    "formal leather shoes": ["office", "formal"], "sandals": ["casual", "lounge"], "slides": ["lounge", "casual"],
    "boots": ["casual", "travel"], "blazer": ["office", "formal", "party"], "denim jacket": ["casual", "travel"],
    "hoodie": ["casual", "lounge"], "bomber jacket": ["casual", "party"], "coat": ["office", "formal"],
}


def _softmax(x: np.ndarray, t: float = 100.0) -> np.ndarray:
    z = (x - x.max(axis=-1, keepdims=True)) * t
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def _probs(emb: Embedder, vecs: np.ndarray, labels: list[str], template: str = "a photo of {}") -> np.ndarray:
    tv = text_vectors(emb, [template.format(lbl) for lbl in labels])
    return _softmax(np.atleast_2d(vecs) @ tv.T)


def style_distribution(emb: Embedder, vecs: np.ndarray) -> list[dict]:
    p = _probs(emb, vecs, list(STYLES.values()))
    return [{k: round(float(v), 4) for k, v in zip(STYLES, row)} for row in p]


def category_probs(emb: Embedder, vecs: np.ndarray) -> list[dict]:
    p = _probs(emb, vecs, list(CATEGORIES.values()))
    return [{k: float(v) for k, v in zip(CATEGORIES, row)} for row in p]


def zero_shot_tags(emb: Embedder, vec: np.ndarray) -> dict:
    v = np.atleast_2d(vec)
    cp = category_probs(emb, v)[0]
    cat = max(cp, key=cp.get)
    subs = SUBTYPES[cat]
    sub_p = _probs(emb, v, subs)[0]
    sub = subs[int(sub_p.argmax())]
    color_p = _probs(emb, v, [f"{c} clothing" for c in COLORS])[0]
    order = np.argsort(-color_p)
    colors = [COLORS[i] for i in order[:2] if color_p[i] > 0.15] or [COLORS[order[0]]]
    pat_p = _probs(emb, v, [f"{p} pattern clothing" for p in PATTERNS])[0]
    form_p = _probs(emb, v, list(FORMALITY.values()))[0]
    formality = int(round(float(np.dot(form_p, list(FORMALITY)))))
    conf = float(min(cp[cat], sub_p.max() * 1.5, 1.0))
    return {
        "is_clothing": True, "category": cat, "subtype": sub,
        "name": f"{colors[0].title()} {sub}", "primary_color": colors[0], "colors": colors,
        "pattern": PATTERNS[int(pat_p.argmax())], "material": "unknown", "fit": "unknown",
        "sleeve": "n/a" if cat != "top" else "unknown", "formality": max(1, min(5, formality)),
        "occasions": OCCASION_BY_SUBTYPE.get(sub, ["casual"]), "seasons": ["all-season"],
        "description": f"Zero-shot tags from image embeddings: {sub}, {colors[0]}.", "confidence": round(conf, 3),
    }


def query_vector(emb: Embedder, occasion: str, context: str) -> np.ndarray:
    text = f"an outfit for {occasion}" + (f": {context.strip()}" if context and context.strip() else "")
    return emb.embed_texts([text[:300]])[0]
