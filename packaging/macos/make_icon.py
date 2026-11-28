"""Render the Fitora app icon (1024 px, macOS shape) and build Fitora.icns with sips + iconutil.
    python packaging/macos/make_icon.py"""
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).parent
S, BODY, R = 1024, 824, 185


def gradient(size):
    a, b, c = (255, 122, 168), (255, 158, 125), (255, 196, 107)
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * size - 2)
            lo, hi, u = (a, b, t / 0.52) if t < 0.52 else (b, c, (t - 0.52) / 0.48)
            px[x, y] = tuple(int(lo[i] + (hi[i] - lo[i]) * u) for i in range(3))
    return im


def glyph(size: int) -> Image.Image:
    """The hanger mark, drawn 4x oversampled for smooth edges (same geometry as web/assets/img/logo.svg)."""
    ss = size * 4
    k = ss / 64
    g = Image.new("L", (ss, ss), 0)
    d = ImageDraw.Draw(g)
    w = int(3.0 * k)
    cx, cy, r = 32 * k, 17.5 * k, 4.6 * k
    d.arc((cx - r, cy - r, cx + r, cy + r), 195, 450, fill=255, width=w)  # hook
    d.line((cx, cy + r - w / 2, cx, 27 * k), fill=255, width=w)
    pts = [(32 * k, 27 * k), (13.5 * k, 40 * k), (15.5 * k, 44.5 * k), (48.5 * k, 44.5 * k), (50.5 * k, 40 * k), (32 * k, 27 * k)]
    d.line(pts, fill=255, width=w, joint="curve")
    for x, y in pts[:-1]:
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=255)
    d.rounded_rectangle((22 * k, 49 * k, 42 * k, 49 * k + w), radius=w / 2, fill=200)
    return g.resize((size, size), Image.LANCZOS)


def render() -> Image.Image:
    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    off = (S - BODY) // 2
    mask = Image.new("L", (BODY * 4, BODY * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, BODY * 4 - 1, BODY * 4 - 1), R * 4, fill=255)
    mask = mask.resize((BODY, BODY), Image.LANCZOS)
    shadow = Image.new("L", (S, S), 0)
    shadow.paste(mask, (off, off + 18))
    shadow = shadow.filter(ImageFilter.GaussianBlur(24)).point(lambda v: v * 0.45)
    canvas.paste(Image.new("RGBA", (S, S), (0, 0, 0, 255)), (0, 0), shadow)
    body = gradient(BODY).convert("RGBA")
    sheen_a = Image.new("L", (BODY, BODY), 0)
    ImageDraw.Draw(sheen_a).ellipse((-BODY * 0.35, -BODY * 0.75, BODY * 0.95, BODY * 0.42), fill=60)
    sheen = Image.new("RGBA", (BODY, BODY), (255, 255, 255, 0))
    sheen.putalpha(sheen_a.filter(ImageFilter.GaussianBlur(60)))
    body = Image.alpha_composite(body, sheen)
    white = Image.new("RGBA", (BODY, BODY), (255, 255, 255, 255))
    body.paste(white, (0, 0), glyph(BODY))
    canvas.paste(body, (off, off), mask)
    return canvas


def main() -> None:
    icon = render()
    icon.save(HERE / "icon-1024.png")
    if not shutil.which("iconutil"):
        print("iconutil not found (macOS only); wrote icon-1024.png")
        return
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "Fitora.iconset"
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                px = size * scale
                name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
                icon.resize((px, px), Image.LANCZOS).save(iconset / name)
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(HERE / "Fitora.icns")], check=True)
    print("wrote", HERE / "Fitora.icns")


if __name__ == "__main__":
    main()
