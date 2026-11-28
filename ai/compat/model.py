"""Learned outfit compatibility: a small set-transformer over item embeddings (OutfitTransformer-style).

Each item = projected image embedding + learned category token. A CLS token attends over the whole outfit and a
linear head outputs P(compatible). The same model trains on:
  * your feedback (worn / liked / saved looks vs disliked looks + sampled negatives)   → ai/compat/train.py
  * distillation from the LLM stylist (silver labels)                                   → backend/services/learning.py
  * Polyvore Outfits (research licence, run on a GPU)                                    → scripts/train_polyvore.py
Negatives: category-preserving random replacement and hard negatives (replacement by a visually similar item).
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SLOTS = ["top", "bottom", "footwear", "outerwear", "accessory", "other"]
SLOT_ID = {s: i for i, s in enumerate(SLOTS)}


def _torch():
    import torch
    import torch.nn as nn

    return torch, nn


def build_model(dim: int, d: int = 128, layers: int = 2, heads: int = 4):
    torch, nn = _torch()

    class OutfitScorer(nn.Module):
        def __init__(self):
            super().__init__()
            self.proj = nn.Sequential(nn.Linear(dim, d), nn.LayerNorm(d))
            self.cat = nn.Embedding(len(SLOTS), d)
            self.cls = nn.Parameter(torch.zeros(1, 1, d))
            layer = nn.TransformerEncoderLayer(d, heads, 2 * d, dropout=0.1, batch_first=True)
            self.enc = nn.TransformerEncoder(layer, layers)
            self.head = nn.Linear(d, 1)

        def forward(self, x, cats, pad):
            h = self.proj(x) + self.cat(cats)
            h = torch.cat([self.cls.expand(h.shape[0], -1, -1), h], dim=1)
            pad = torch.cat([torch.zeros(pad.shape[0], 1, dtype=torch.bool, device=pad.device), pad], dim=1)
            return self.head(self.enc(h, src_key_padding_mask=pad)[:, 0]).squeeze(-1)

    return OutfitScorer()


@dataclass
class Outfit:
    vecs: list[np.ndarray]
    cats: list[str]


def batchify(outfits: list[Outfit], dim: int, max_items: int = 6):
    torch, _ = _torch()
    n = len(outfits)
    x = np.zeros((n, max_items, dim), np.float32)
    c = np.zeros((n, max_items), np.int64)
    pad = np.ones((n, max_items), bool)
    for i, o in enumerate(outfits):
        for j, (v, cat) in enumerate(list(zip(o.vecs, o.cats))[:max_items]):
            x[i, j], c[i, j], pad[i, j] = v, SLOT_ID.get(cat, 5), False
    return torch.from_numpy(x), torch.from_numpy(c), torch.from_numpy(pad)


def make_negatives(pos: list[list[int]], pool: dict[str, list[int]], cat_of: dict[int, str],
                   vec_of: dict[int, np.ndarray], per_pos: int = 3, hard_frac: float = 0.4,
                   rng: random.Random | None = None) -> list[list[int]]:
    """Category-preserving replacements; a share are 'hard' (replace with a visually similar item of that slot)."""
    rng = rng or random.Random(0)
    pos_set = {tuple(sorted(p)) for p in pos}
    negs = []
    for p in pos:
        for _ in range(per_pos):
            o = list(p)
            k = rng.randrange(len(o))
            cat = cat_of[o[k]]
            choices = [i for i in pool.get(cat, []) if i not in o]
            if not choices:
                continue
            if rng.random() < hard_frac and o[k] in vec_of:
                sims = sorted(choices, key=lambda i: -float(vec_of[i] @ vec_of[o[k]]) if i in vec_of else 0)
                o[k] = rng.choice(sims[:3])
            else:
                o[k] = rng.choice(choices)
            if tuple(sorted(o)) not in pos_set:
                negs.append(o)
    return negs


def auc(scores: list[float], labels: list[int]) -> float:
    pos = [s for s, y in zip(scores, labels) if y == 1]
    neg = [s for s, y in zip(scores, labels) if y == 0]
    if not pos or not neg:
        return float("nan")
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def train(pos: list[Outfit], neg: list[Outfit], dim: int, epochs: int = 40, lr: float = 2e-3, seed: int = 0,
          val_frac: float = 0.2, device: str = "cpu", log=None) -> tuple[object, dict]:
    """Outfit-level split (no outfit appears in both train and validation). Returns (model, metrics)."""
    torch, nn = _torch()
    torch.manual_seed(seed)
    rng = random.Random(seed)
    data = [(o, 1) for o in pos] + [(o, 0) for o in neg]
    rng.shuffle(data)
    n_val = max(2, int(len(data) * val_frac)) if len(data) >= 10 else 0
    val, tr = data[:n_val], data[n_val:]
    model = build_model(dim).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-2)
    lossf = nn.BCEWithLogitsLoss()
    for ep in range(epochs):
        model.train()
        rng.shuffle(tr)
        for i in range(0, len(tr), 32):
            b = tr[i:i + 32]
            x, c, p = batchify([o for o, _ in b], dim)
            y = torch.tensor([float(t) for _, t in b])
            opt.zero_grad()
            loss = lossf(model(x.to(device), c.to(device), p.to(device)), y.to(device))
            loss.backward()
            opt.step()
        if log and (ep + 1) % 10 == 0:
            log(f"epoch {ep + 1}/{epochs} loss {float(loss):.3f}")
    metrics = {"n_train": len(tr), "n_val": len(val), "epochs": epochs}
    if val:
        s = predict(model, [o for o, _ in val], dim, device)
        metrics["val_auc"] = round(auc(s, [y for _, y in val]), 4)
    return model, metrics


def predict(model, outfits: list[Outfit], dim: int, device: str = "cpu") -> list[float]:
    torch, _ = _torch()
    if not outfits:
        return []
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(outfits), 256):
            x, c, p = batchify(outfits[i:i + 256], dim)
            out += torch.sigmoid(model(x.to(device), c.to(device), p.to(device))).cpu().tolist()
    return out


def save(model, path: Path, meta: dict) -> None:
    torch, _ = _torch()
    torch.save(model.state_dict(), path)
    path.with_suffix(".json").write_text(json.dumps(meta, indent=2))


def load(path: Path):
    torch, _ = _torch()
    meta = json.loads(path.with_suffix(".json").read_text())
    model = build_model(meta["dim"])
    model.load_state_dict(torch.load(path, map_location="cpu"))
    model.eval()
    return model, meta
