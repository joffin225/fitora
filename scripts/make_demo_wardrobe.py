"""Draw an illustrated sample wardrobe for the public demo (no real photos are ever published).

    python scripts/make_demo_wardrobe.py OUT_DIR      → OUT_DIR/*.jpg + OUT_DIR/wardrobe.json (tags)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HEX = {"white": "#f3f2ee", "navy": "#24304d", "light blue": "#9cc3e6", "olive": "#6b6b3a", "maroon": "#6e1f2a",
       "black": "#1c1c1f", "grey": "#8a8d91", "beige": "#d8c7a6", "khaki": "#bfae82", "denim": "#3c5a80",
       "light denim": "#7d9cc2", "brown": "#6b4a31", "tan": "#c19a6b", "mustard": "#c9a227", "rust": "#a8482a",
       "charcoal": "#3a3d42", "pink": "#e8a0b8", "cream": "#ece2c8", "green": "#3c8a4a", "lavender": "#b8a6d9"}

# id, kind, name, subtype, category, colour, pattern, formality, occasions, material
ITEMS = [
    ("s1", "shirt", "White oxford shirt", "oxford shirt", "top", "white", "solid", 4, ["office", "formal", "date"], "cotton"),
    ("s2", "shirt", "Light blue formal shirt", "formal shirt", "top", "light blue", "solid", 4, ["office", "formal"], "cotton"),
    ("s3", "shirt", "Navy checked shirt", "casual shirt", "top", "navy", "checked", 3, ["casual", "date", "office"], "cotton"),
    ("s4", "shirt", "Olive linen shirt", "linen shirt", "top", "olive", "solid", 3, ["casual", "date", "travel"], "linen"),
    ("s5", "shirt", "Maroon striped shirt", "casual shirt", "top", "maroon", "striped", 3, ["party", "date"], "cotton"),
    ("s6", "kurta", "Cream kurta", "kurta", "top", "cream", "solid", 3, ["ethnic", "party"], "cotton"),
    ("t1", "tee", "Black crew-neck tee", "t-shirt", "top", "black", "solid", 2, ["casual", "travel"], "cotton"),
    ("t2", "tee", "White graphic tee", "graphic t-shirt", "top", "white", "graphic", 2, ["casual", "lounge"], "cotton"),
    ("t3", "polo", "Mustard polo", "polo", "top", "mustard", "solid", 3, ["casual", "travel"], "pique cotton"),
    ("t4", "polo", "Navy polo", "polo", "top", "navy", "solid", 3, ["casual", "office", "travel"], "pique cotton"),
    ("b1", "trousers", "Charcoal formal trousers", "formal trousers", "bottom", "charcoal", "solid", 4, ["office", "formal"], "wool blend"),
    ("b2", "trousers", "Beige chinos", "chinos", "bottom", "beige", "solid", 3, ["office", "casual", "date"], "cotton"),
    ("b3", "trousers", "Khaki chinos", "chinos", "bottom", "khaki", "solid", 3, ["casual", "travel"], "cotton"),
    ("b4", "jeans", "Dark denim jeans", "slim jeans", "bottom", "denim", "solid", 3, ["casual", "date", "party"], "denim"),
    ("b5", "jeans", "Light wash jeans", "jeans", "bottom", "light denim", "solid", 2, ["casual", "travel"], "denim"),
    ("b6", "shorts", "Olive shorts", "shorts", "bottom", "olive", "solid", 2, ["casual", "lounge", "sport"], "cotton"),
    ("b7", "trousers", "White linen trousers", "linen trousers", "bottom", "white", "solid", 3, ["ethnic", "casual"], "linen"),
    ("f1", "sneaker", "White leather sneakers", "sneakers", "footwear", "white", "solid", 3, ["casual", "date", "travel"], "leather"),
    ("f2", "loafer", "Brown loafers", "loafers", "footwear", "brown", "solid", 4, ["office", "date", "party"], "leather"),
    ("f3", "derby", "Black derby shoes", "derby shoes", "footwear", "black", "solid", 5, ["office", "formal"], "leather"),
    ("f4", "sandal", "Tan sandals", "sandals", "footwear", "tan", "solid", 1, ["lounge", "casual"], "suede"),
    ("f5", "sneaker", "Grey running shoes", "running shoes", "footwear", "grey", "solid", 1, ["sport", "travel"], "mesh"),
    ("o1", "blazer", "Navy blazer", "blazer", "outerwear", "navy", "solid", 4, ["office", "formal", "party"], "wool blend"),
    ("o2", "hoodie", "Grey hoodie", "hoodie", "outerwear", "grey", "solid", 2, ["casual", "lounge", "travel"], "fleece"),
    ("o3", "jacket", "Denim jacket", "denim jacket", "outerwear", "denim", "solid", 3, ["casual", "travel"], "denim"),
    ("a1", "belt", "Brown leather belt", "belt", "accessory", "brown", "solid", 3, ["office", "casual", "date"], "leather"),
]


def shade(hex_color: str, f: float) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(max(0, min(255, int(c * f))) for c in (r, g, b))


def pattern(d: ImageDraw.ImageDraw, box, kind: str, base: str):
    x0, y0, x1, y1 = box
    line = shade(base, 1.55) if shade(base, 1)[0] < 128 else shade(base, 0.7)
    if kind == "striped":
        for x in range(x0, x1, 22):
            d.line((x, y0, x, y1), fill=line, width=5)
    elif kind == "checked":
        for x in range(x0, x1, 36):
            d.line((x, y0, x, y1), fill=line, width=4)
        for y in range(y0, y1, 36):
            d.line((x0, y, x1, y), fill=line, width=4)
    elif kind == "graphic":
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2 - 30
        d.ellipse((cx - 58, cy - 58, cx + 58, cy + 58), outline="#ff7aa8", width=10)
        d.line((cx - 40, cy + 40, cx + 40, cy - 40), fill="#ffc46b", width=10)


def draw(kind: str, color: str, pat: str) -> Image.Image:
    W = 640
    im = Image.new("RGB", (W, W), (238, 233, 228))
    bg = ImageDraw.Draw(im)
    for y in range(W):  # soft studio backdrop
        bg.line((0, y, W, y), fill=(242 - y // 40, 236 - y // 40, 230 - y // 45))
    sh = Image.new("L", (W, W), 0)
    d = ImageDraw.Draw(sh)
    c, dark = HEX[color], shade(HEX[color], 0.78)
    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    g = ImageDraw.Draw(layer)
    if kind in ("shirt", "tee", "polo", "kurta", "blazer", "hoodie", "jacket"):
        long = kind in ("shirt", "kurta", "blazer", "hoodie", "jacket")
        body_bottom = 560 if kind == "kurta" else 520
        body = [(210, 130), (270, 110), (370, 110), (430, 130), (450, body_bottom), (190, body_bottom)]
        sl = [(210, 130), (110, 330 if long else 230), (160, 350 if long else 255), (215, 230)]
        sr = [(430, 130), (530, 330 if long else 230), (480, 350 if long else 255), (425, 230)]
        for poly in (sl, sr, body):
            g.polygon(poly, fill=c)
            d.polygon([(x + 10, y + 14) for x, y in poly], fill=120)
        pat_layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        pattern(ImageDraw.Draw(pat_layer), (100, 100, 540, body_bottom), pat, c)
        clip = Image.new("L", (W, W), 0)
        for poly in (sl, sr, body):
            ImageDraw.Draw(clip).polygon(poly, fill=255)
        layer.paste(pat_layer, (0, 0), Image.composite(pat_layer.getchannel("A"), Image.new("L", (W, W), 0), clip))
        for poly in (sl, sr):
            g.polygon(poly, outline=dark)
        if kind in ("shirt", "polo", "kurta", "blazer", "jacket"):
            g.polygon([(270, 110), (320, 160), (300, 175), (262, 128)], fill=shade(c, 1.08), outline=dark)
            g.polygon([(370, 110), (320, 160), (340, 175), (378, 128)], fill=shade(c, 1.08), outline=dark)
            end = 300 if kind == "polo" else body_bottom - 20
            g.line((320, 165, 320, end), fill=dark, width=3)
            for y in range(195, end, 55 if kind != "polo" else 45):
                g.ellipse((314, y, 326, y + 12), fill=shade(c, 0.6))
        else:
            g.arc((280, 85, 360, 150), 0, 180, fill=dark, width=8)
        if kind == "blazer":
            g.polygon([(270, 110), (320, 330), (300, 340), (240, 150)], fill=shade(c, 0.9))
            g.polygon([(370, 110), (320, 330), (340, 340), (400, 150)], fill=shade(c, 0.9))
        if kind == "hoodie":
            g.ellipse((255, 60, 385, 160), fill=shade(c, 0.9))
            g.rectangle((250, 400, 390, 470), fill=shade(c, 0.88))
    elif kind in ("trousers", "jeans", "shorts"):
        leg = 330 if kind == "shorts" else 570
        left = [(215, 90), (322, 90), (318, 200), (290, leg), (205, leg)]
        right = [(318, 90), (425, 90), (435, leg), (350, leg), (322, 200)]
        for poly in (left, right):
            g.polygon(poly, fill=c, outline=dark)
            d.polygon([(x + 10, y + 14) for x, y in poly], fill=120)
        g.rectangle((215, 85, 425, 115), fill=shade(c, 0.88))
        if kind == "jeans":
            g.line((240, 115, 270, 170), fill=shade(c, 1.4), width=3)
            g.line((400, 115, 370, 170), fill=shade(c, 1.4), width=3)
    elif kind == "belt":
        g.rounded_rectangle((90, 290, 550, 340), 20, fill=c)
        d.rounded_rectangle((100, 304, 560, 354), 20, fill=120)
        g.rounded_rectangle((250, 280, 320, 350), 10, outline="#c9b37a", width=9)
    else:  # footwear: a pair in profile
        for dx, dy in ((0, 0), (50, 150)):
            if kind == "sandal":
                g.rounded_rectangle((120 + dx, 260 + dy, 450 + dx, 300 + dy), 20, fill=shade(c, 0.7))
                g.rounded_rectangle((170 + dx, 225 + dy, 250 + dx, 275 + dy), 10, fill=c)
                g.rounded_rectangle((300 + dx, 225 + dy, 380 + dx, 275 + dy), 10, fill=c)
            else:
                top = 170 if kind in ("sneaker", "derby") else 190
                g.polygon([(120 + dx, 300 + dy), (130 + dx, top + 40 + dy), (230 + dx, top + dy), (330 + dx, top + 50 + dy),
                           (460 + dx, 250 + dy), (470 + dx, 300 + dy)], fill=c, outline=dark)
                g.rectangle((118 + dx, 296 + dy, 472 + dx, 318 + dy), fill="#f4f4f2" if kind == "sneaker" else shade(c, 0.6))
                if kind in ("sneaker", "derby"):
                    for k in range(4):
                        g.line((235 + k * 22 + dx, top + 20 + dy, 255 + k * 22 + dx, top + 40 + dy), fill=shade(c, 0.6), width=4)
            d.rounded_rectangle((130 + dx, 310 + dy, 480 + dx, 330 + dy), 10, fill=110)
    im.paste(Image.new("RGB", (W, W), (90, 80, 75)), (0, 0), sh.filter(ImageFilter.GaussianBlur(14)).point(lambda v: v // 3))
    im.paste(layer, (0, 0), layer)
    return im


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    meta = []
    for iid, kind, name, sub, cat, color, pat, form, occ, mat in ITEMS:
        draw(kind, color, pat).save(out / f"{iid}.jpg", quality=90)
        meta.append({"file": f"{iid}.jpg", "name": name, "subtype": sub, "category": cat, "primary_color": color,
                     "colors": [color], "pattern": pat, "formality": form, "occasions": occ, "material": mat,
                     "seasons": ["winter"] if mat in ("fleece", "wool blend") else ["all-season"],
                     "fit": "regular", "sleeve": "n/a" if cat != "top" else ("half" if kind in ("tee", "polo") else "full"),
                     "description": f"Illustration of a {name.lower()}."})
    (out / "wardrobe.json").write_text(json.dumps(meta, indent=2))
    print(f"Drew {len(meta)} garments in {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "demo_wardrobe"))
