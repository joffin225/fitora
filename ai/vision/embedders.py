"""Fashion image-text embedders (one shared space for photos and text).

| key                  | model                               | licence    | library    |
|----------------------|-------------------------------------|------------|------------|
| marqo-fashionsiglip  | Marqo/marqo-fashionSigLIP (default) | Apache-2.0 | open_clip  |
| fashion-clip         | patrickjohncyh/fashion-clip         | MIT        | transformers |
| siglip2              | google/siglip2-base-patch16-224     | Apache-2.0 | transformers |
| fake                 | deterministic, for tests            | -          | numpy      |

Heavy libraries (torch, open_clip, transformers) are imported lazily so the app starts without them.
"""
from __future__ import annotations

import hashlib
import logging
import threading
from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np
from PIL import Image

log = logging.getLogger(__name__)

MODELS = {
    "marqo-fashionsiglip": {"hf": "Marqo/marqo-fashionSigLIP", "lib": "open_clip", "licence": "Apache-2.0",
                            "label": "Marqo FashionSigLIP (fashion-tuned SigLIP)"},
    "fashion-clip": {"hf": "patrickjohncyh/fashion-clip", "lib": "transformers-clip", "licence": "MIT",
                     "label": "FashionCLIP"},
    "siglip2": {"hf": "google/siglip2-base-patch16-224", "lib": "transformers-siglip", "licence": "Apache-2.0",
                "label": "SigLIP 2 (general)"},
    "fake": {"hf": "", "lib": "fake", "licence": "-", "label": "Fake (tests)"},
}


def _norm(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float32)
    n = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.maximum(n, 1e-8)


class Embedder(ABC):
    key = "base"
    dim = 0

    @abstractmethod
    def embed_images(self, paths: list[Path]) -> np.ndarray: ...

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> np.ndarray: ...


class FakeEmbedder(Embedder):
    """Colour histogram + hashed projection: similar images get similar vectors; texts hash to stable vectors."""
    key, dim = "fake", 64

    def _proj(self, seed: str, n: int) -> np.ndarray:
        rng = np.random.default_rng(int(hashlib.md5(seed.encode()).hexdigest()[:8], 16))
        return rng.standard_normal(n)

    def embed_images(self, paths):
        out = []
        for p in paths:
            im = Image.open(p).convert("RGB").resize((16, 16))
            a = np.asarray(im, dtype=np.float32).reshape(-1, 3) / 255.0
            hist = np.concatenate([np.histogram(a[:, c], bins=8, range=(0, 1))[0] for c in range(3)]).astype(np.float32)
            v = np.concatenate([hist / hist.sum(), self._proj(Path(p).name[:6], self.dim - 24) * 0.05])
            out.append(v)
        return _norm(np.stack(out))

    def embed_texts(self, texts):
        return _norm(np.stack([self._proj(t.lower(), self.dim) for t in texts]))


class TorchEmbedder(Embedder):
    def __init__(self, key: str, device: str = "auto"):
        import torch

        self.key, self.spec, self.torch = key, MODELS[key], torch
        if device == "auto":
            device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        lib, hf = self.spec["lib"], self.spec["hf"]
        if lib == "open_clip":
            import open_clip

            self.model, _, self.pre = open_clip.create_model_and_transforms(f"hf-hub:{hf}")
            self.tok = open_clip.get_tokenizer(f"hf-hub:{hf}")
            self.model = self.model.to(device).eval()
            self._img = lambda x: self.model.encode_image(x)
            self._txt = lambda t: self.model.encode_text(self.tok(t).to(device))
            self._prep = lambda ims: torch.stack([self.pre(i) for i in ims])
        else:
            from transformers import AutoModel, AutoProcessor

            self.model = AutoModel.from_pretrained(hf).to(device).eval()
            self.proc = AutoProcessor.from_pretrained(hf)
            pad = {"padding": "max_length", "max_length": 64} if lib == "transformers-siglip" else {"padding": True}
            self._prep = lambda ims: self.proc(images=ims, return_tensors="pt")["pixel_values"]
            self._img = lambda x: _features(self.model.get_image_features(pixel_values=x))
            self._txt = lambda t: _features(self.model.get_text_features(
                **{k: v.to(device) for k, v in self.proc(text=t, return_tensors="pt", truncation=True, **pad).items()
                   if k in ("input_ids", "attention_mask")}))
        with torch.no_grad():
            self.dim = int(self._txt(["a shirt"]).shape[-1])

    def embed_images(self, paths):
        outs = []
        with self.torch.no_grad():
            for i in range(0, len(paths), 16):
                ims = [Image.open(p).convert("RGB") for p in paths[i:i + 16]]
                outs.append(self._img(self._prep(ims).to(self.device)).float().cpu().numpy())
        return _norm(np.concatenate(outs)) if outs else np.zeros((0, self.dim), np.float32)

    def embed_texts(self, texts):
        with self.torch.no_grad():
            return _norm(self._txt(list(texts)).float().cpu().numpy())


def _features(out):
    """transformers 5 may return a model output object instead of a tensor."""
    return getattr(out, "pooler_output", None) if not hasattr(out, "shape") else out


_lock = threading.Lock()
_cache: dict[tuple[str, str], Embedder] = {}
_text_cache: dict[tuple[str, str], np.ndarray] = {}


def get_embedder(key: str, device: str = "auto") -> Embedder:
    if key not in MODELS:
        raise ValueError(f"Unknown embedder '{key}'. Choose one of {list(MODELS)}")
    with _lock:
        if (key, device) not in _cache:
            log.info("loading embedder %s", key)
            _cache[(key, device)] = FakeEmbedder() if key == "fake" else TorchEmbedder(key, device)
        return _cache[(key, device)]


def loaded(key: str) -> bool:
    return any(k == key for k, _ in _cache)


def text_vectors(emb: Embedder, texts: list[str]) -> np.ndarray:
    """Cached text embeddings (prompt vocabularies are re-used on every request)."""
    missing = [t for t in texts if (emb.key, t) not in _text_cache]
    if missing:
        vecs = emb.embed_texts(missing)
        for t, v in zip(missing, vecs):
            _text_cache[(emb.key, t)] = v
    return np.stack([_text_cache[(emb.key, t)] for t in texts])
