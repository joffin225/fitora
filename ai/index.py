"""Vector search over item embeddings. Exact numpy search for personal wardrobes (fast and simplest); FAISS
(inner-product index) when a catalogue grows past a few thousand items, e.g. a shop catalogue."""
from __future__ import annotations

import numpy as np

FAISS_THRESHOLD = 2000


class VectorIndex:
    def __init__(self, ids: list[int], vecs: np.ndarray):
        self.ids = list(ids)
        self.vecs = np.ascontiguousarray(vecs, dtype=np.float32)
        self.faiss = None
        if len(self.ids) >= FAISS_THRESHOLD:
            try:
                import faiss

                self.faiss = faiss.IndexFlatIP(self.vecs.shape[1])
                self.faiss.add(self.vecs)
            except ImportError:
                self.faiss = None

    def search(self, query: np.ndarray, k: int = 10, exclude: set[int] | None = None) -> list[tuple[int, float]]:
        exclude = exclude or set()
        if not self.ids:
            return []
        q = np.ascontiguousarray(query, dtype=np.float32).reshape(1, -1)
        n = min(len(self.ids), k + len(exclude))
        if self.faiss is not None:
            sims, idx = self.faiss.search(q, n)
            pairs = [(self.ids[i], float(s)) for s, i in zip(sims[0], idx[0]) if i >= 0]
        else:
            sims = self.vecs @ q[0]
            order = np.argsort(-sims)[:n]
            pairs = [(self.ids[i], float(sims[i])) for i in order]
        return [(i, s) for i, s in pairs if i not in exclude][:k]
