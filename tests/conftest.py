"""Tests run the whole pipeline with fake models (no Ollama, no PyTorch downloads) in a temporary home."""
from __future__ import annotations

import io
import os

import pytest
from PIL import Image, ImageDraw

os.environ.update({"FITORA_LLM_PROVIDER": "fake", "FITORA_EMBEDDER": "fake", "FITORA_WEATHER": "false",
                   "FITORA_NO_WORKER": "1", "FITORA_UI_PASSWORD": "", "FITORA_API_KEY": ""})

COLORS = {"white": (240, 240, 236), "navy": (31, 42, 68), "beige": (216, 199, 166), "black": (20, 20, 20),
          "olive": (107, 107, 58), "grey": (138, 141, 145), "brown": (107, 74, 49), "blue": (47, 111, 191),
          "tan": (193, 154, 107), "maroon": (110, 31, 42)}
WARDROBE = ["white shirt", "navy shirt", "olive shirt", "maroon tee", "beige chinos", "navy jeans",
            "black formal trousers", "grey shorts", "white sneakers", "brown loafers", "tan sandals",
            "navy blazer", "brown belt"]


def make_image(name: str) -> bytes:
    color = next((c for w, c in COLORS.items() if w in name), (120, 120, 120))
    im = Image.new("RGB", (220, 260), (235, 230, 225))
    d = ImageDraw.Draw(im)
    d.rectangle((40, 40, 180, 220), fill=color)
    seed = sum(ord(ch) * (k + 1) for k, ch in enumerate(name))  # make every garment photo unique
    d.rectangle((seed % 150, 10 + seed % 30, seed % 150 + 25, 30 + seed % 30), fill=((seed * 7) % 255, 90, 160))
    if "stripe" in name:
        for y in range(40, 220, 14):
            d.line((40, y, 180, y), fill=(255, 255, 255), width=3)
    buf = io.BytesIO()
    im.save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture(scope="session")
def home(tmp_path_factory):
    h = tmp_path_factory.mktemp("fitora_home")
    os.environ["FITORA_HOME"] = str(h)
    from backend import db
    from backend.core.config import reload_settings

    reload_settings()
    db.reset_connection()
    return h


@pytest.fixture(scope="session")
def client(home):
    from fastapi.testclient import TestClient

    from backend.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def stocked(client):
    """A tagged, embedded wardrobe built through the real API + job pipeline."""
    from backend.services import jobs

    files = [("file", (f"{n.replace(' ', '_')}.jpg", make_image(n), "image/jpeg")) for n in WARDROBE]
    r = client.post("/items/upload", files=files)
    assert r.status_code == 201, r.text
    jobs.run_until_idle()
    return client
