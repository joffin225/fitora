from backend.services import jobs


def test_pipeline_tags_and_embeds_everything(stocked):
    items = stocked.get("/items").json()
    assert len(items) == 13
    assert all(i["status"] == "ready" for i in items), [i.get("error") for i in items]
    cats = {i["category"] for i in items}
    assert {"top", "bottom", "footwear", "outerwear", "accessory"} <= cats
    job = stocked.get("/jobs").json()[0]
    assert [s["name"] for s in job["stages"]] == ["embed", "tag", "check"]


def test_every_algorithm_returns_valid_outfits(stocked):
    ids = {i["id"]: i for i in stocked.get("/items").json()}
    for algo in ("hybrid", "hybrid_llm", "llm", "rules", "similarity"):
        r = stocked.post("/looks/recommend", json={"occasion": "office", "context": "client meeting",
                                                   "algorithm": algo}).json()
        assert r["outfits"], (algo, r)
        for o in r["outfits"]:
            cats = [ids[i]["category"] for i in o["item_ids"]]
            assert cats[:3] == ["top", "bottom", "footwear"], (algo, cats)
            assert o["reasons"] and o["scores"]["final"] > 0


def test_feedback_trains_preferences_and_replace(stocked):
    r = stocked.post("/looks/recommend", json={"occasion": "casual"}).json()
    a, b = r["outfits"][0], r["outfits"][1]
    assert stocked.post(f"/looks/{a['look_id']}/feedback", json={"kind": "wear"}).json()["status"] == "worn"
    stocked.post(f"/looks/{b['look_id']}/feedback", json={"kind": "dislike"})
    jobs.run_until_idle()
    pref = stocked.get("/jobs", params={"kind": "train_preference"}).json()[0]
    assert pref["status"] == "done" and pref["result"]["pairs"] >= 1
    shoe = a["item_ids"][2]
    alts = stocked.get(f"/looks/{a['look_id']}/alternatives", params={"item_id": shoe}).json()
    assert alts
    new = stocked.post(f"/looks/{a['look_id']}/replace",
                       json={"item_id": shoe, "new_item_id": alts[0]["item"]["id"]}).json()
    assert alts[0]["item"]["id"] in new["item_ids"]
    assert stocked.get("/looks", params={"view": "worn"}).json()


def test_lab_arena_leaderboard_evaluate_and_training(stocked):
    arena = stocked.post("/lab/arena", json={"occasion": "date"}).json()
    assert "algorithm" not in arena["a"]  # blind comparison
    reveal = stocked.post(f"/lab/arena/{arena['id']}/vote", json={"winner": "a"}).json()
    assert reveal["a"] and reveal["b"]
    board = stocked.get("/lab/leaderboard").json()
    assert board["votes"] == 1 and {r["algorithm"] for r in board["board"]} >= {"hybrid", "rules"}
    # enough positives to train the compatibility model
    for occ in ("office", "casual", "date", "party", "travel", "formal"):
        for algo in ("hybrid", "rules", "llm"):
            for o in stocked.post("/looks/recommend", json={"occasion": occ, "algorithm": algo}).json()["outfits"]:
                stocked.post(f"/looks/{o['look_id']}/feedback", json={"kind": "like"})
    job = stocked.post("/lab/train", json={"source": "feedback"}).json()["job_id"]
    jobs.run_until_idle()
    j = stocked.get(f"/jobs/{job}").json()
    assert j["status"] == "done", j["error"]
    assert stocked.get("/lab/models").json()["models"]
    ev = stocked.post("/lab/evaluate", json={}).json()
    assert ev["current"]["fitb"]["n"] > 0 and len(ev["ablations"]) == 4


def test_complete_the_look_similar_and_review(stocked):
    items = stocked.get("/items").json()
    top = next(i for i in items if i["category"] == "top")
    r = stocked.post(f"/items/{top['id']}/complete", json={}).json()
    assert r["outfits"] and all(o["item_ids"][0] == top["id"] for o in r["outfits"])
    assert stocked.get(f"/items/{top['id']}/similar").json()
    assert stocked.post("/items/confirm-clean").status_code == 200
    edited = stocked.patch(f"/items/{top['id']}", json={"fields": {"name": "My favourite shirt"}}).json()
    assert edited["review_state"] == "confirmed" and edited["user_edited"] == 1


def test_profile_analysis_job(stocked):
    from tests.conftest import make_image

    stocked.post("/profile/photos", files=[("file", ("me.jpg", make_image("me"), "image/jpeg"))])
    job = stocked.post("/profile/analyze").json()["job_id"]
    jobs.run_until_idle()
    assert stocked.get(f"/jobs/{job}").json()["status"] == "done"
    assert stocked.get("/profile").json()["profile"]["analysis"]["undertone"] == "warm"
    assert stocked.put("/profile", json={"city": "", "favorite_colors": ["navy"]}).json()["profile"][
        "favorite_colors"] == ["navy"]


def test_media_and_settings(stocked):
    it = stocked.get("/items").json()[0]
    assert stocked.get(f"/media/thumb/{it['image']}").status_code == 200
    assert stocked.get("/media/thumb/../fitora.db").status_code == 404
    s = stocked.get("/system/settings").json()
    assert s["vision"]["embedder"] == "fake"
    h = stocked.get("/system/health").json()
    assert h["app"] == "Fitora" and h["ok"]
