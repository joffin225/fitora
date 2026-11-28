def test_password_protects_api_and_media(client, monkeypatch):
    from backend.core.config import reload_settings

    monkeypatch.setenv("FITORA_UI_PASSWORD", "s3cret-pass")
    monkeypatch.setenv("FITORA_API_KEY", "key-123")
    reload_settings()
    try:
        client.cookies.clear()
        assert client.get("/system/stats").status_code == 401
        assert client.get("/media/thumb/x.jpg").status_code == 401
        assert client.get("/healthz").status_code == 200
        assert client.get("/auth/status").json()["auth_required"] is True
        assert client.post("/auth/login", json={"password": "nope"}).status_code == 401
        assert client.post("/auth/login", json={"password": "s3cret-pass"}).status_code == 200
        assert client.get("/system/stats").status_code == 200
        client.cookies.clear()
        assert client.get("/system/stats", headers={"X-API-Key": "key-123"}).status_code == 200
    finally:
        monkeypatch.delenv("FITORA_UI_PASSWORD")
        monkeypatch.delenv("FITORA_API_KEY")
        reload_settings()
        client.cookies.clear()


def test_web_app_served_with_csp(client):
    r = client.get("/")
    assert r.status_code == 200 and "Fitora" in r.text
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert client.get("/nope-api").status_code == 404
