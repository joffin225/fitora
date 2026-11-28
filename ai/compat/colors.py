"""Colour knowledge for outfit harmony: fashion colour names → hue / saturation / lightness, plus neutrals."""
from __future__ import annotations

import colorsys

# name: (hex, is_neutral). "Earthy" tones (olive, khaki, tan, brown, camel) behave as neutrals in menswear.
PALETTE = {
    "white": ("#f5f5f2", True), "off-white": ("#efeadf", True), "ivory": ("#f2ecd8", True), "cream": ("#eadfc4", True),
    "black": ("#141414", True), "charcoal": ("#36393d", True), "grey": ("#8a8d91", True), "gray": ("#8a8d91", True),
    "silver": ("#b9bcc0", True), "navy": ("#1f2a44", True), "denim": ("#3c5a80", True), "indigo": ("#2e3a6b", True),
    "beige": ("#d8c7a6", True), "khaki": ("#bfae82", True), "tan": ("#c19a6b", True), "camel": ("#b98a52", True),
    "brown": ("#6b4a31", True), "taupe": ("#8b7d6b", True), "olive": ("#6b6b3a", True), "stone": ("#c9c1b1", True),
    "blue": ("#2f6fbf", False), "light blue": ("#9cc3e6", False), "sky blue": ("#86bde8", False),
    "royal blue": ("#2b4fbf", False), "teal": ("#1f7a7a", False), "turquoise": ("#3cc2c2", False),
    "green": ("#3c8a4a", False), "mint": ("#a8dcc0", False), "sage": ("#9cae8f", False), "forest green": ("#244f2e", False),
    "yellow": ("#e8c93a", False), "mustard": ("#c9a227", False), "gold": ("#c9a640", False),
    "orange": ("#e07a2e", False), "rust": ("#a8482a", False), "coral": ("#ee7b6a", False), "peach": ("#f2b49a", False),
    "red": ("#c0392b", False), "maroon": ("#6e1f2a", False), "burgundy": ("#6a1b2e", False), "wine": ("#5e1a2a", False),
    "pink": ("#e88fb0", False), "dusty pink": ("#d4a1a6", False), "magenta": ("#c2338a", False),
    "lavender": ("#b8a6d9", False), "lilac": ("#c3a6d8", False), "purple": ("#6b3fa0", False),
    "dark purple": ("#432a5e", False), "violet": ("#7c4fc4", False),
}
ALIASES = {"off white": "off-white", "light grey": "grey", "dark grey": "charcoal", "light gray": "grey",
           "dark blue": "navy", "dark navy": "navy", "midnight blue": "navy", "dark green": "forest green",
           "light pink": "pink", "dark red": "maroon", "wine red": "wine", "multi": "grey", "multicolor": "grey"}


def lookup(name: str | None) -> tuple[str, bool]:
    n = (name or "").strip().lower()
    n = ALIASES.get(n, n)
    if n in PALETTE:
        return n, PALETTE[n][1]
    for word in sorted(PALETTE, key=len, reverse=True):  # "dark wash blue" → "blue"
        if word in n:
            return word, PALETTE[word][1]
    return "grey", True


def hsl(name: str) -> tuple[float, float, float]:
    key, _ = lookup(name)
    h = PALETTE[key][0].lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
    return hh * 360, ss, ll


def hex_of(name: str) -> str:
    return PALETTE[lookup(name)[0]][0]


def hue_distance(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def harmony(colors: list[str]) -> tuple[float, str]:
    """Score 0..1 for a list of main colours (top, bottom, shoes, …) and a short human reason."""
    names = [lookup(c)[0] for c in colors if c]
    if not names:
        return 0.6, "Colours unknown"
    chroma = [n for n in names if not PALETTE[n][1]]
    uniq_chroma = list(dict.fromkeys(chroma))
    lights = [hsl(n)[2] for n in names[:2]]
    contrast = abs(lights[0] - lights[1]) if len(lights) == 2 else 0.3
    if not uniq_chroma:
        if len(set(names[:2])) == 1 and names[0] not in ("white", "black", "navy", "grey"):
            score, why = 0.72, f"Tonal {names[0]} look"
        else:
            score, why = 0.9, f"Neutral palette ({', '.join(dict.fromkeys(names))})"
    elif len(uniq_chroma) == 1:
        score, why = 0.95, f"{uniq_chroma[0].title()} accent on neutrals"
        if chroma.count(uniq_chroma[0]) >= 2:
            score, why = 0.74, f"Repeated {uniq_chroma[0]} (matchy)"
    elif len(uniq_chroma) == 2:
        d = hue_distance(hsl(uniq_chroma[0])[0], hsl(uniq_chroma[1])[0])
        if d <= 35:
            score, why = 0.84, f"Analogous colours ({uniq_chroma[0]} + {uniq_chroma[1]})"
        elif 150 <= d <= 210:
            score, why = 0.78, f"Complementary colours ({uniq_chroma[0]} + {uniq_chroma[1]})"
        else:
            score, why = 0.42, f"{uniq_chroma[0].title()} and {uniq_chroma[1]} may clash"
    else:
        score, why = 0.3, "Too many competing colours"
    if contrast >= 0.25:
        score = min(1.0, score + 0.05)
    elif contrast < 0.08 and len(names) >= 2 and names[0] != names[1]:
        score -= 0.05
    return round(max(0.0, score), 3), why
