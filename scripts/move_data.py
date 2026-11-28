"""Move a Fitora wardrobe (photos, tags, looks, feedback, trained models) from one data folder to another.

Typical use: you tried Fitora from source (./data) and now use the Mac app.

    python3 scripts/move_data.py                                  # ./data  ->  the Mac app's data folder
    python3 scripts/move_data.py --from /old/data --to /new/data  # any two data folders

Safe by design:
  * refuses to run while the Fitora app is open (quit it first);
  * backs up whatever the destination already holds to data.backup-YYYYmmdd-HHMMSS next to it;
  * copies the database with SQLite's online backup (consistent even if a source server is still running);
  * keeps the destination's own settings (model choices) unless --with-settings;
  * points trained-model records at their new location.
Standard library only: runs with any Python 3.9+.
"""
from __future__ import annotations

import argparse
import json
import shutil
import socket
import sqlite3
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_DATA = Path.home() / "Library" / "Application Support" / "Fitora" / "data"


def app_running() -> bool:
    try:
        out = subprocess.run(["pgrep", "-f", "Fitora.app/Contents|desktop/main.py"], capture_output=True, text=True)
        if out.stdout.strip():
            return True
    except OSError:
        pass
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", 47900)) == 0:
            try:
                with urllib.request.urlopen("http://127.0.0.1:47900/system/health", timeout=2) as r:
                    return json.loads(r.read()).get("app") == "Fitora"
            except (OSError, ValueError):
                return True
    return False


def counts(db: Path) -> dict:
    con = sqlite3.connect(db)
    try:
        q = lambda sql: con.execute(sql).fetchone()[0]  # noqa: E731
        return {"items": q("SELECT COUNT(*) FROM items"), "looks": q("SELECT COUNT(*) FROM looks"),
                "photos of you": q("SELECT COUNT(*) FROM user_photos"),
                "trained models": q("SELECT COUNT(*) FROM compat_models")}
    except sqlite3.Error:
        return {}
    finally:
        con.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="src", type=Path, default=ROOT / "data", help="source data folder (default ./data)")
    ap.add_argument("--to", dest="dst", type=Path, default=APP_DATA, help="destination (default: the Mac app)")
    ap.add_argument("--with-settings", action="store_true", help="also copy the source's settings.json")
    ap.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    a = ap.parse_args()
    src, dst = a.src.expanduser().resolve(), a.dst.expanduser()
    db = src / "fitora.db"
    if not db.exists():
        print(f"No Fitora database in {src}")
        return 1
    if dst.resolve() == src:
        print("Source and destination are the same folder.")
        return 1
    if app_running():
        print("Fitora is open. Quit it first (Fitora menu → Quit), then run this again.")
        return 1
    print(f"From: {src}\n  {counts(db)}\nTo:   {dst}")
    if dst.exists() and (dst / "fitora.db").exists():
        print(f"  currently {counts(dst / 'fitora.db')} (will be backed up, not deleted)")
    if not a.yes and input("Move this wardrobe? [y/N] ").strip().lower() != "y":
        print("Cancelled.")
        return 1

    old_settings = None
    if dst.exists() and any(dst.iterdir()):
        backup = dst.with_name(f"{dst.name}.backup-{datetime.now():%Y%m%d-%H%M%S}")
        shutil.move(str(dst), str(backup))
        print(f"Backed up the existing data to {backup}")
        if (backup / "settings.json").exists():
            old_settings = (backup / "settings.json").read_text()
    dst.mkdir(parents=True, exist_ok=True)

    source = sqlite3.connect(db)
    target = sqlite3.connect(dst / "fitora.db")
    source.backup(target)
    source.close()
    for sub in ("images", "thumbs", "models"):
        if (src / sub).is_dir():
            shutil.copytree(src / sub, dst / sub, dirs_exist_ok=True)
        else:
            (dst / sub).mkdir(exist_ok=True)
    (dst / "logs").mkdir(exist_ok=True)
    rows = target.execute("SELECT id, path FROM compat_models").fetchall()
    for mid, path in rows:
        if path:
            target.execute("UPDATE compat_models SET path=? WHERE id=?", (str(dst / "models" / Path(path).name), mid))
    target.commit()
    target.close()
    if a.with_settings and (src / "settings.json").exists():
        shutil.copy(src / "settings.json", dst / "settings.json")
    elif old_settings is not None:
        (dst / "settings.json").write_text(old_settings)
    print(f"Done: {counts(dst / 'fitora.db')}\nOpen Fitora: your wardrobe, looks and trained models are there.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
