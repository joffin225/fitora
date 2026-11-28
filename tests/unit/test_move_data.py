"""scripts/move_data.py: copies a data folder, backs up the destination, keeps its settings, fixes model paths."""
import importlib.util
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load():
    spec = importlib.util.spec_from_file_location("move_data", ROOT / "scripts" / "move_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_data(d: Path, items: int, model_path: str | None = None):
    (d / "images").mkdir(parents=True)
    (d / "thumbs").mkdir()
    (d / "models").mkdir()
    (d / "images" / "item_a.jpg").write_bytes(b"x")
    con = sqlite3.connect(d / "fitora.db")
    con.executescript("CREATE TABLE items (id INTEGER); CREATE TABLE looks (id INTEGER); CREATE TABLE user_photos (id INTEGER);"
                      "CREATE TABLE compat_models (id INTEGER PRIMARY KEY, path TEXT);")
    con.executemany("INSERT INTO items VALUES (?)", [(i,) for i in range(items)])
    if model_path:
        con.execute("INSERT INTO compat_models (path) VALUES (?)", (model_path,))
        (d / "models" / Path(model_path).name).write_bytes(b"m")
    con.commit()
    con.close()


def test_move_backs_up_and_rewrites(tmp_path, monkeypatch):
    mod = load()
    src, dst = tmp_path / "src", tmp_path / "app" / "data"
    make_data(src, 5, "/old/place/models/compat_1.pt")
    make_data(dst, 0)
    (dst / "settings.json").write_text('{"llm.model": "app-choice"}')
    monkeypatch.setattr(mod, "app_running", lambda: False)
    monkeypatch.setattr(sys, "argv", ["move_data.py", "--from", str(src), "--to", str(dst), "--yes"])
    assert mod.main() == 0
    con = sqlite3.connect(dst / "fitora.db")
    assert con.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 5
    assert con.execute("SELECT path FROM compat_models").fetchone()[0] == str(dst / "models" / "compat_1.pt")
    assert (dst / "images" / "item_a.jpg").exists() and (dst / "models" / "compat_1.pt").exists()
    assert "app-choice" in (dst / "settings.json").read_text()
    assert len(list((tmp_path / "app").glob("data.backup-*"))) == 1


def test_refuses_while_app_open(tmp_path, monkeypatch):
    mod = load()
    make_data(tmp_path / "src", 1)
    monkeypatch.setattr(mod, "app_running", lambda: True)
    monkeypatch.setattr(sys, "argv", ["move_data.py", "--from", str(tmp_path / "src"), "--to", str(tmp_path / "d"), "--yes"])
    assert mod.main() == 1 and not (tmp_path / "d").exists()
