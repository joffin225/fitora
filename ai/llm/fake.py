"""Deterministic fake LLM for tests and CI: the whole pipeline runs in seconds without any model."""
from __future__ import annotations

import re

from ai.llm.base import LLMClient

KEYWORDS = [
    ("footwear", "sneakers", ["sneaker", "shoe", "loafer", "sandal", "boot", "slide"]),
    ("bottom", "jeans", ["jean", "trouser", "chino", "short", "jogger", "pant"]),
    ("outerwear", "blazer", ["blazer", "jacket", "hoodie", "coat"]),
    ("accessory", "belt", ["belt", "watch", "cap"]),
    ("top", "shirt", ["shirt", "tee", "polo", "top", "kurta"]),
]
COLORS = ["white", "black", "navy", "grey", "beige", "olive", "maroon", "blue", "brown", "tan", "green", "red"]


class FakeLLM(LLMClient):
    provider = "fake"
    local = True

    def generate_json(self, prompt, schema, *, images=None, system=None, temperature=0.1, text_only=False, hint=None):
        props = set(schema.get("properties", {}))
        if "category" in props:
            return self._garment(hint or "")
        if "skin_tone" in props:
            return {"skin_tone": "medium", "undertone": "warm", "hair": "short dark", "build": "average",
                    "height_impression": "average", "current_style": "smart casual",
                    "flattering_colors": ["navy", "olive", "white"], "colors_to_use_carefully": ["neon yellow"],
                    "fit_advice": ["Regular fits through the shoulder"], "summary": "Warm undertone, classic palette."}
        if "picks" in props:  # hybrid_llm reranker
            n = len(re.findall(r"^\s*\[\d+\]", prompt, re.M)) or 3
            return {"picks": [{"candidate": i, "title": f"Pick {i + 1}", "why": "Balanced colours and dress code.",
                               "tips": ["Tuck in the shirt"]} for i in range(min(3, n))], "notes": ""}
        if "outfits" in props:  # full LLM stylist
            sections = {}
            for title, key in (("TOPS", "top"), ("BOTTOMS", "bottom"), ("FOOTWEAR", "footwear")):
                block = re.search(rf"{title}:\n((?:  #\d+:.*\n?)+)", prompt)
                sections[key] = [int(x) for x in re.findall(r"#(\d+):", block.group(1))] if block else []
            outs = []
            n = min(3, *(len(v) for v in sections.values())) if all(sections.values()) else 0
            for i in range(n):
                outs.append({"title": f"Look {i + 1}", "top_id": sections["top"][i], "bottom_id": sections["bottom"][i],
                             "footwear_id": sections["footwear"][i], "outerwear_id": 0, "accessory_ids": [],
                             "why": "Fake stylist pick.", "styling_tips": [], "confidence": 7})
            return {"outfits": outs, "notes": ""}
        return {}

    @staticmethod
    def _garment(hint: str) -> dict:
        h = hint.lower()
        cat, sub = "top", "shirt"
        for c, s, words in KEYWORDS:
            if any(w in h for w in words):
                cat, sub = c, s
                break
        color = next((c for c in COLORS if c in h), "navy")
        formality = {"blazer": 4, "belt": 3}.get(sub, 3 if cat != "footwear" else 2)
        if "formal" in h or "trouser" in h or "loafer" in h:
            formality = 4
        return {"is_clothing": True, "category": cat, "subtype": sub, "name": f"{color.title()} {sub}",
                "primary_color": color, "colors": [color], "pattern": "striped" if "stripe" in h else "solid",
                "material": "cotton", "fit": "regular", "sleeve": "full" if cat == "top" else "n/a",
                "formality": formality, "occasions": ["casual", "office"] if formality >= 3 else ["casual"],
                "seasons": ["all-season"], "description": f"A {color} {sub}.", "confidence": 0.9}

    def health(self) -> dict:
        return {"ok": True, "local": True, "model": "fake", "message": "Fake model (tests)"}
