import numpy as np

from ai.ranking.engine import Context, Engine, Wardrobe, similarity_baseline


def wardrobe():
    rng = np.random.default_rng(0)
    rows = [
        (1, "top", "oxford shirt", "white", 4, ["office"]), (2, "top", "t-shirt", "maroon", 2, ["casual"]),
        (3, "top", "polo", "navy", 3, ["casual", "office"]),
        (4, "bottom", "formal trousers", "black", 4, ["office"]), (5, "bottom", "shorts", "grey", 2, ["casual"]),
        (6, "bottom", "chinos", "beige", 3, ["office", "casual"]),
        (7, "footwear", "loafers", "brown", 4, ["office"]), (8, "footwear", "sandals", "tan", 1, ["lounge"]),
        (9, "footwear", "sneakers", "white", 3, ["casual"]), (10, "outerwear", "blazer", "navy", 4, ["office"]),
        (11, "accessory", "belt", "brown", 3, ["office"]),
    ]
    items = {i: {"id": i, "category": c, "subtype": s, "name": f"{col} {s}", "primary_color": col, "formality": f,
                 "occasions": o, "seasons": ["all-season"], "pattern": "solid", "active": 1}
             for i, c, s, col, f, o in rows}
    vecs = {i: v / np.linalg.norm(v) for i, v in ((i, rng.standard_normal(16)) for i in items)}
    styles = {i: {"formal": 0.7 if items[i]["formality"] >= 4 else 0.2,
                  "casual": 0.3 if items[i]["formality"] >= 4 else 0.8} for i in items}
    return Wardrobe(items, vecs, styles)


def test_office_prefers_formal_pieces():
    eng = Engine(wardrobe(), Context("office", "client meeting"))
    best = eng.diversify(eng.assemble(), k=3)
    assert len(best) == 3
    top_ids = [o["item_ids"][0] for o in best]
    assert len(set(top_ids)) == 3  # diversity: never the same top twice
    assert 4 in best[0]["item_ids"] or 6 in best[0]["item_ids"]
    assert 5 not in best[0]["item_ids"]  # no shorts at the office


def test_rain_penalises_open_shoes_and_explains_it():
    w = wardrobe()
    dry = Engine(w, Context("casual", weather={"max_c": 26, "min_c": 20, "rain_chance": 0}))
    wet = Engine(w, Context("casual", weather={"max_c": 26, "min_c": 20, "rain_chance": 95}))
    assert wet.item_context(w.items[8])[0] < dry.item_context(w.items[8])[0]
    out = wet.assemble()[0]
    texts = " ".join(r["text"] for r in wet.explain(out)["reasons"])
    assert "Formality" in texts


def test_weights_change_the_ranking_signal_mix():
    eng = Engine(wardrobe(), Context("office"), weights={"compatibility": 1, "context": 0, "preference": 0,
                                                         "availability": 0})
    s = eng.score([eng.wr.items[1], eng.wr.items[4], eng.wr.items[7]])
    assert abs(s["final"] - s["compatibility"]) < 1e-6


def test_alternatives_and_anchor():
    eng = Engine(wardrobe(), Context("office"))
    alts = eng.alternatives([1, 4, 7], 7, k=2)
    assert alts and all(a["item"]["category"] == "footwear" for a in alts)
    anchored = eng.assemble(anchor=eng.wr.items[2])
    assert all(o["item_ids"][0] == 2 for o in anchored)


def test_rules_only_and_similarity_baseline():
    w = wardrobe()
    assert Engine(w, Context("office"), use_embeddings=False).assemble()
    assert similarity_baseline(Engine(w, Context("casual")), 2)
