import os


def test_external_llm_is_blocked_by_default(home, monkeypatch):
    from ai.llm import factory
    from backend.core.config import reload_settings

    monkeypatch.setenv("FITORA_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    reload_settings()
    try:
        c = factory.get_llm()
        assert c.provider == "blocked" and not c.health()["ok"]
        monkeypatch.setenv("FITORA_ALLOW_EXTERNAL_LLM", "true")
        reload_settings()
        c = factory.get_llm()
        assert c.provider == "gemini" and c.model.startswith("gemini")
    finally:
        monkeypatch.setenv("FITORA_LLM_PROVIDER", "fake")
        monkeypatch.delenv("FITORA_ALLOW_EXTERNAL_LLM", raising=False)
        reload_settings()
    assert os.environ["FITORA_LLM_PROVIDER"] == "fake"


def test_name_category_mismatch_is_flagged(home):
    from backend import db
    from backend.services import wardrobe

    db.init()
    iid = db.insert("items", {"hash": "x1", "image": "x.jpg", "status": "ready", "category": "top",
                              "name": "Striped Joggers", "subtype": "joggers", "confidence": 0.9, "tag_source": "vlm"})
    assert "name_category_mismatch" in wardrobe.check_flags(wardrobe.get_item(iid))
    db.execute("DELETE FROM items WHERE id=?", (iid,))
