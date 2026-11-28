"""Public GitHub Pages site: landing page + a read-only live demo of the real web app.

  # 1) (occasionally, locally) run real Fitora on the ILLUSTRATED sample wardrobe and snapshot it for the demo
  python scripts/build_site.py demo                  # add --llm to include the AI-stylist algorithms (needs Ollama)

  # 2) (CI, or locally to preview) assemble the site into _site/
  python scripts/build_site.py build --repo your-name/fitora
  python -m http.server -d _site 8080                # preview at http://localhost:8080

The demo is the exact same web/ app with window.FITORA_DEMO set: GETs and recommendations are answered from the
snapshot and every change is politely refused. Only illustrated garments are published, never real photos.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
SITE_SRC = ROOT / "site"
DEMO_DIR = SITE_SRC / "demo"
OCCASIONS = ["office", "casual", "date", "party", "formal", "travel", "sport", "lounge", "ethnic"]
FAST_ALGOS = ["hybrid", "rules", "similarity"]
LLM_ALGOS = ["hybrid_llm", "llm"]


def url_for(path: str, params: dict | None = None) -> str:
    """Must match urlFor() in web/assets/js/core.js (sorted keys, encodeURIComponent)."""
    items = sorted((k, v) for k, v in (params or {}).items() if v not in (None, ""))
    q = "&".join(f"{quote(str(k), safe='-_.!~*()')}={quote(str(v), safe='-_.!~*()')}" for k, v in items)
    return f"{path}?{q}" if q else path


def demo(with_llm: bool) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="fitora-demo-"))
    wardrobe_dir = tmp / "wardrobe"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_demo_wardrobe.py"), str(wardrobe_dir)], check=True)
    os.environ.update({"FITORA_HOME": str(tmp / "home"), "FITORA_UI_PASSWORD": "", "FITORA_API_KEY": "",
                       "FITORA_NO_WORKER": "1", "FITORA_WEATHER": "false", "FITORA_TAGGING": "zero-shot"})
    sys.path.insert(0, str(ROOT))
    from fastapi.testclient import TestClient

    from backend import db
    from backend.main import app
    from backend.services import images, jobs

    data: dict[str, object] = {}
    posts: dict[str, dict] = {}
    with TestClient(app) as c:
        meta = json.loads((wardrobe_dir / "wardrobe.json").read_text())
        for m in meta:  # known tags (the garments are drawn by us), so no AI tagging is needed
            h, name = images.ingest((wardrobe_dir / m["file"]).read_bytes(), "item")
            fields = {k: v for k, v in m.items() if k != "file"}
            db.insert("items", {"hash": h, "source": m["file"], "image": name, "status": "ready", "tag_source": "demo",
                                "review_state": "confirmed", "confidence": 1.0, **fields})
        db.execute("UPDATE items SET review_state='suggested', flags='[\"low_confidence\"]' WHERE source IN ('s6.jpg','t2.jpg')")
        jobs.enqueue("embed_all")
        jobs.run_until_idle(600)
        db.execute("UPDATE items SET flags='[\"low_confidence\"]', review_state='suggested' WHERE source IN ('s6.jpg','t2.jpg')")
        c.put("/profile", json={"name": "Sam", "favorite_colors": ["navy", "olive"], "styles": ["smart_casual", "casual"]})
        algos = FAST_ALGOS + (LLM_ALGOS if with_llm else [])
        for occ in OCCASIONS:
            for algo in algos:
                if algo in LLM_ALGOS and occ not in ("office", "casual", "date"):
                    continue
                r = c.post("/looks/recommend", json={"occasion": occ, "algorithm": algo}).json()
                posts.setdefault("/looks/recommend", {})[f"{occ}|{algo}"] = r
                if algo == "hybrid":
                    posts["/looks/recommend"][occ] = r
        # a sample history so My looks / evaluation have something to show (all illustrated, all labelled demo)
        for occ in ("office", "casual", "date", "travel"):
            o = posts["/looks/recommend"][f"{occ}|hybrid"]["outfits"]
            c.post(f"/looks/{o[0]['look_id']}/feedback", json={"kind": "wear"})
            c.post(f"/looks/{o[1]['look_id']}/feedback", json={"kind": "like"})
            if len(o) > 2:
                c.post(f"/looks/{o[2]['look_id']}/feedback", json={"kind": "save"})
        jobs.run_until_idle(120)
        items = c.get("/items").json()
        for it in items:
            iid = it["id"]
            data[f"/items/{iid}"] = c.get(f"/items/{iid}").json()
            data[url_for(f"/items/{iid}/similar")] = c.get(f"/items/{iid}/similar").json()
            posts.setdefault(f"/items/{iid}/complete", {})["default"] = c.post(f"/items/{iid}/complete", json={}).json()
        for path, params in [("/items", None), ("/items/review", None), ("/system/stats", None), ("/system/health", None),
                             ("/system/settings", None), ("/profile", None), ("/lab/algorithms", None),
                             ("/lab/leaderboard", None), ("/lab/weights", None), ("/lab/models", None),
                             ("/looks", {"view": "worn"}), ("/looks", {"view": "saved"}), ("/looks", {"view": "liked"}),
                             ("/jobs", {"kind": "process_item", "limit": 50})]:
            r = c.get(path, params=params)
            r.raise_for_status()
            data[url_for(path, params)] = r.json()
        data["/weather"] = None
        posts["/lab/evaluate"] = {"default": c.post("/lab/evaluate", json={}).json()}
        media = Path(os.environ["FITORA_HOME"])
    # never publish details of the machine the snapshot was taken on
    st = data["/system/settings"]
    st["storage"] = {"home": "~/Fitora/data", "seed_dir": "~/Pictures/wardrobe"}
    st["vision"]["device"] = "auto"
    for chk in data["/system/health"]["checks"].values():
        for k in ("path", "free_gb", "installed"):
            chk.pop(k, None)
    blob = json.dumps({"get": data, "post": posts}, ensure_ascii=False, separators=(",", ":"))
    leaks = re.findall(r"(/Users/[^\"]+|/private/[^\"]+|/home/[^\"]+|[A-Za-z]:\\\\Users[^\"]+)", blob)
    if leaks:
        raise SystemExit(f"Refusing to write demo data: local paths found, e.g. {leaks[0][:80]}")
    if DEMO_DIR.exists():
        shutil.rmtree(DEMO_DIR)
    (DEMO_DIR / "media" / "thumb").mkdir(parents=True)
    (DEMO_DIR / "media" / "img").mkdir(parents=True)
    for f in (media / "thumbs").glob("*.jpg"):
        shutil.copy(f, DEMO_DIR / "media" / "thumb" / f.name)
    for f in (media / "images").glob("*.jpg"):
        shutil.copy(f, DEMO_DIR / "media" / "img" / f.name)
    (DEMO_DIR / "demo-data.js").write_text("// Generated by scripts/build_site.py demo: real Fitora results on an "
                                           f"illustrated sample wardrobe.\nwindow.FITORA_DEMO = {blob};\n")
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"Wrote {DEMO_DIR / 'demo-data.js'}: {len(data)} GET responses, {sum(len(v) for v in posts.values())} recommendation snapshots")


def build(repo: str, out: Path, site_url: str | None = None) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE_SRC, out, ignore=shutil.ignore_patterns("demo"))
    demo_out = out / "demo"
    shutil.copytree(ROOT / "web", demo_out)
    if DEMO_DIR.exists():
        for item in DEMO_DIR.iterdir():
            (shutil.copytree if item.is_dir() else shutil.copy)(item, demo_out / item.name)
    index = demo_out / "index.html"
    index.write_text(index.read_text().replace("<!--DEMO-->", '<script src="demo-data.js"></script>')
                     .replace("<title>Fitora</title>", "<title>Fitora · Live demo</title>"))
    owner, _, name = repo.partition("/")
    host = f"{owner.lower()}.github.io"
    site_url = (site_url or (f"https://{host}/" if name.lower() == host else f"https://{host}/{name}/")).rstrip("/") + "/"
    version = re.search(r'VERSION = "(.+?)"', (ROOT / "backend" / "version.py").read_text())[1]
    values = {"{{REPO}}": repo, "{{OWNER}}": owner, "{{NAME}}": name, "{{SITE_URL}}": site_url, "{{VERSION}}": version}
    for f in out.rglob("*"):
        if f.is_file() and f.suffix in {".html", ".js", ".css", ".txt", ".xml"} and "demo" not in f.relative_to(out).parts:
            text = f.read_text()
            if "{{" in text:
                for k, v in values.items():
                    text = text.replace(k, v)
                f.write_text(text)
    (out / ".nojekyll").write_text("")
    print(f"Built {out} for {repo} -> {site_url}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="snapshot real results on the illustrated sample wardrobe")
    d.add_argument("--llm", action="store_true", help="also snapshot the AI-stylist algorithms (needs Ollama)")
    b = sub.add_parser("build", help="assemble the static site")
    b.add_argument("--repo", default=os.getenv("GITHUB_REPOSITORY", "your-name/fitora"))
    b.add_argument("--out", type=Path, default=ROOT / "_site")
    b.add_argument("--site-url")
    a = ap.parse_args()
    if a.cmd == "demo":
        demo(a.llm)
    else:
        build(a.repo, a.out, a.site_url)


if __name__ == "__main__":
    main()
