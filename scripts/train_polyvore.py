"""Train Fitora's compatibility model (the OutfitTransformer-style set-transformer) on Polyvore Outfits.

    python scripts/train_polyvore.py --data /path/to/polyvore_outfits --split nondisjoint --out polyvore.pt
    python scripts/train_polyvore.py ... --register ~/Library/Application\\ Support/Fitora/data   # make it selectable in the Lab

Expected layout (the Polyvore Outfits release by Vasileva et al., 2018; check the dataset's README if yours differs):
  polyvore_item_metadata.json                 {item_id: {"semantic_category": "tops", ...}}
  images/<item_id>.jpg
  <split>/train.json, valid.json, test.json   [{"set_id": "...", "items": [{"item_id": "...", "index": 1}, ...]}]
  <split>/compatibility_test.txt              "<label> <set_id>_<index> <set_id>_<index> ..."
  <split>/fill_in_blank_test.json             [{"question": [...], "answers": [...], "blank_position": n}]

Licence: Polyvore Outfits is for non-commercial research. A model trained on it inherits those terms.
Use the SAME embedder as your Fitora install (default marqo-fashionsiglip): models only work with their embedder.
Hardware: embedding ~250k images takes hours on a laptop; use a GPU machine (--device cuda).
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.compat import model as compat  # noqa: E402
from ai.vision.embedders import get_embedder  # noqa: E402

SLOT = {"tops": "top", "bottoms": "bottom", "shoes": "footwear", "outerwear": "outerwear", "all-body": "top",
        "bags": "accessory", "jewellery": "accessory", "accessories": "accessory", "sunglasses": "accessory",
        "hats": "accessory", "scarves": "accessory"}


def load_split(data: Path, split: str, part: str) -> list[dict]:
    return json.loads((data / split / f"{part}.json").read_text())


def embed_all(data: Path, item_ids: list[str], emb_key: str, device: str) -> dict[str, np.ndarray]:
    cache = data / f".fitora_{emb_key}.npz"
    have: dict[str, np.ndarray] = {}
    if cache.exists():
        z = np.load(cache)
        have = dict(zip(z["ids"].tolist(), z["vecs"]))
    todo = [i for i in item_ids if i not in have and (data / "images" / f"{i}.jpg").exists()]
    if todo:
        emb = get_embedder(emb_key, device)
        for k in range(0, len(todo), 256):
            chunk = todo[k:k + 256]
            vecs = emb.embed_images([data / "images" / f"{i}.jpg" for i in chunk])
            have.update(zip(chunk, vecs))
            print(f"embedded {min(k + 256, len(todo))}/{len(todo)}", flush=True)
        ids = list(have)
        np.savez(cache, ids=np.array(ids), vecs=np.stack([have[i] for i in ids]))
    return have


def to_outfit(item_ids, vecs, cat) -> compat.Outfit | None:
    ids = [i for i in item_ids if i in vecs and i in cat][:6]
    return compat.Outfit([vecs[i] for i in ids], [cat[i] for i in ids]) if len(ids) >= 2 else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--split", default="nondisjoint", choices=["nondisjoint", "disjoint"])
    ap.add_argument("--embedder", default="marqo-fashionsiglip")
    ap.add_argument("--device", default="auto")
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--limit", type=int, default=0, help="use only the first N training outfits (quick runs)")
    ap.add_argument("--out", type=Path, default=Path("polyvore_compat.pt"))
    ap.add_argument("--register", type=Path, help="Fitora data folder: copy the model there and list it in the Lab")
    a = ap.parse_args()

    meta = json.loads((a.data / "polyvore_item_metadata.json").read_text())
    cat = {i: SLOT.get(m.get("semantic_category", ""), "other") for i, m in meta.items()}
    train = load_split(a.data, a.split, "train")
    if a.limit:
        train = train[:a.limit]
    test = load_split(a.data, a.split, "test")
    by_set = {o["set_id"]: {it["index"]: it["item_id"] for it in o["items"]} for o in train + test}
    needed = sorted({it["item_id"] for o in train + test for it in o["items"]})
    vecs = embed_all(a.data, needed, a.embedder, a.device)
    dim = len(next(iter(vecs.values())))

    pos_ids = [[it["item_id"] for it in o["items"]] for o in train]
    pool: dict[str, list[str]] = {}
    for i in {x for o in pos_ids for x in o}:
        if i in vecs:
            pool.setdefault(cat.get(i, "other"), []).append(i)
    neg_ids = compat.make_negatives(pos_ids, pool, cat, vecs, per_pos=1, hard_frac=0.3, rng=random.Random(0))
    pos = [o for o in (to_outfit(p, vecs, cat) for p in pos_ids) if o]
    neg = [o for o in (to_outfit(n, vecs, cat) for n in neg_ids) if o]
    print(f"training on {len(pos)} outfits + {len(neg)} sampled negatives (dim {dim})")
    model, metrics = compat.train(pos, neg, dim, epochs=a.epochs, val_frac=0.05, log=print)

    def ref(r):  # "<set_id>_<index>" -> item_id
        sid, _, idx = r.rpartition("_")
        return by_set.get(sid, {}).get(int(idx)) if idx.isdigit() else None

    comp = a.data / a.split / "compatibility_test.txt"
    if comp.exists():
        scores, labels = [], []
        for line in comp.read_text().split("\n"):
            parts = line.split()
            if len(parts) < 3:
                continue
            o = to_outfit([ref(r) for r in parts[1:]], vecs, cat)
            if o:
                scores.append(compat.predict(model, [o], dim)[0])
                labels.append(int(parts[0]))
        metrics["test_compat_auc"] = round(compat.auc(scores, labels), 4)
    fitb_file = a.data / a.split / "fill_in_blank_test.json"
    if fitb_file.exists():
        hits = n = 0
        for q in json.loads(fitb_file.read_text()):
            qs = [ref(r) for r in q["question"]]
            sid = q["question"][0].rpartition("_")[0]
            cands = [(r, ref(r)) for r in q["answers"]]
            outs = [to_outfit(qs + [c], vecs, cat) for _, c in cands]
            if not all(outs):
                continue
            s = compat.predict(model, outs, dim)
            best = cands[int(np.argmax(s))][0]
            hits += best.rpartition("_")[0] == sid
            n += 1
        metrics["test_fitb_accuracy"] = round(hits / n, 4) if n else None
    compat.save(model, a.out, {"dim": dim, "embedder": a.embedder, "source": f"polyvore-{a.split}", **metrics})
    print("metrics:", json.dumps(metrics))
    print("saved", a.out)
    if a.register:
        target = a.register / "models" / a.out.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(a.out.read_bytes())
        target.with_suffix(".json").write_text(a.out.with_suffix(".json").read_text())
        con = sqlite3.connect(a.register / "fitora.db")
        con.execute("INSERT INTO compat_models (source, embedder, n_pos, n_neg, metrics, path, active) VALUES (?,?,?,?,?,?,0)",
                    (f"polyvore-{a.split}", a.embedder, len(pos), len(neg),
                     json.dumps({"val_auc": metrics.get("test_compat_auc") or metrics.get("val_auc"), **metrics}), str(target)))
        con.commit()
        print("registered in", a.register, "(turn it on in Algorithm Lab → Models)")


if __name__ == "__main__":
    main()
