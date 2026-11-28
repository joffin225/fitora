"""The Polyvore trainer runs end to end on a tiny synthetic dataset in the official layout (fake embedder)."""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def test_polyvore_training_script(tmp_path):
    data = tmp_path / "polyvore_outfits"
    (data / "images").mkdir(parents=True)
    (data / "nondisjoint").mkdir()
    meta, outfits = {}, []
    palette = {"tops": (30, 40, 80), "bottoms": (200, 190, 160), "shoes": (240, 240, 240)}
    for s in range(24):
        items = []
        for k, cat in enumerate(("tops", "bottoms", "shoes"), start=1):
            iid = f"{s}{k}"
            base = palette[cat] if s % 2 == 0 else tuple(255 - c for c in palette[cat])
            Image.new("RGB", (32, 32), base).save(data / "images" / f"{iid}.jpg")
            meta[iid] = {"semantic_category": cat}
            items.append({"item_id": iid, "index": k})
        outfits.append({"set_id": f"set{s}", "items": items})
    (data / "polyvore_item_metadata.json").write_text(json.dumps(meta))
    (data / "nondisjoint" / "train.json").write_text(json.dumps(outfits[:18]))
    (data / "nondisjoint" / "test.json").write_text(json.dumps(outfits[18:]))
    (data / "nondisjoint" / "compatibility_test.txt").write_text(
        "1 set18_1 set18_2 set18_3\n0 set18_1 set19_2 set20_3\n1 set20_1 set20_2 set20_3\n")
    (data / "nondisjoint" / "fill_in_blank_test.json").write_text(json.dumps(
        [{"question": ["set18_1", "set18_2"], "answers": ["set18_3", "set19_3"], "blank_position": 3}]))
    out = tmp_path / "poly.pt"
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "train_polyvore.py"), "--data", str(data), "--embedder",
                        "fake", "--epochs", "3", "--out", str(out)], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-1500:]
    assert out.exists() and "test_compat_auc" in out.with_suffix(".json").read_text()
