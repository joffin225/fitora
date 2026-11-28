from ai.compat import rules
from ai.compat.colors import harmony, lookup


def test_colour_lookup_handles_fashion_names():
    assert lookup("Dark wash blue")[0] == "blue"
    assert lookup("off white")[0] == "off-white"
    assert lookup("navy")[1] is True  # neutral


def test_neutrals_beat_clashing_colours():
    good, _ = harmony(["navy", "beige", "white"])
    clash, why = harmony(["red", "green", "white"])
    assert good > 0.8 and clash < 0.6 and "clash" in why


def test_formality_and_patterns():
    items = [{"category": "top", "formality": 4, "pattern": "checked"},
             {"category": "bottom", "formality": 4, "pattern": "solid"}]
    assert rules.formality_score(items)[0] == 1.0
    assert rules.pattern_score(items)[0] == 1.0
    items[1]["pattern"] = "striped"
    assert rules.pattern_score(items)[0] < 0.5
    items[1]["formality"] = 1
    assert rules.formality_score(items)[0] < 0.5


def test_style_coherence_uses_distributions():
    same = [{"formal": 0.9, "casual": 0.1}, {"formal": 0.8, "casual": 0.2}]
    mixed = [{"formal": 0.95, "casual": 0.05}, {"formal": 0.05, "casual": 0.95}]
    assert rules.style_score(same)[0] > rules.style_score(mixed)[0]
