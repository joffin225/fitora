import numpy as np

from ai.compat import model as compat
from ai.ranking.preference import PreferenceModel


def test_bpr_learns_a_colour_preference():
    rng = np.random.default_rng(1)
    dim = 8
    m = PreferenceModel(0)
    size = m.w.shape[0]
    a = np.zeros(size); a[0] = 1        # "liked" feature
    b = np.zeros(size); b[1] = 1        # "disliked" feature
    pairs = [(a + rng.normal(0, .05, size), b + rng.normal(0, .05, size)) for _ in range(30)]
    info = m.fit(pairs, epochs=50)
    assert info["train_pair_accuracy"] > 0.9
    assert m.raw(a) > m.raw(b)
    del dim


def test_compat_model_learns_separable_outfits():
    rng = np.random.default_rng(0)
    dim = 16
    good = rng.standard_normal(dim)
    pos = [compat.Outfit([good + rng.normal(0, .3, dim) for _ in range(3)], ["top", "bottom", "footwear"])
           for _ in range(40)]
    neg = [compat.Outfit([rng.standard_normal(dim) for _ in range(3)], ["top", "bottom", "footwear"])
           for _ in range(40)]
    model, metrics = compat.train(pos, neg, dim, epochs=25)
    assert metrics["val_auc"] > 0.75


def test_negative_sampling_preserves_categories():
    pos = [[1, 2, 3]]
    pool = {"top": [1, 4], "bottom": [2, 5], "footwear": [3, 6]}
    cat_of = {1: "top", 4: "top", 2: "bottom", 5: "bottom", 3: "footwear", 6: "footwear"}
    negs = compat.make_negatives(pos, pool, cat_of, {}, per_pos=5)
    assert negs and all([cat_of[i] for i in n] == ["top", "bottom", "footwear"] for n in negs)
