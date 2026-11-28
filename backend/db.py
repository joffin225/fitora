"""SQLite storage (WAL). Small, file-based, zero setup; one writer lock keeps background jobs and requests safe.

Migrates the v0.1 "Outfit Recommender" database (data/wardrobe.db) in place on first start.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from typing import Any, Iterable

import numpy as np

from backend.core.config import get_settings

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None
_conn_path = None

JSON_FIELDS = {"colors", "occasions", "seasons", "flags", "analysis", "favorite_colors", "avoid_colors", "styles",
               "fits", "item_ids", "scores", "reasons", "weather", "params", "payload", "stages", "result",
               "style", "tips", "metrics", "outfits"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hash TEXT UNIQUE, source TEXT, image TEXT,
    status TEXT DEFAULT 'queued',          -- queued | processing | ready | error
    error TEXT,
    category TEXT, subtype TEXT, name TEXT, primary_color TEXT, colors TEXT DEFAULT '[]', pattern TEXT,
    material TEXT, fit TEXT, sleeve TEXT, formality INTEGER, occasions TEXT DEFAULT '[]', seasons TEXT DEFAULT '[]',
    description TEXT,
    review_state TEXT DEFAULT 'suggested', -- suggested (AI) | confirmed (you)
    flags TEXT DEFAULT '[]', tag_source TEXT, confidence REAL,
    user_edited INTEGER DEFAULT 0, active INTEGER DEFAULT 1,
    last_worn TEXT, wear_count INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS item_vectors (
    item_id INTEGER NOT NULL, model TEXT NOT NULL, dim INTEGER, vec BLOB, style TEXT DEFAULT '{}',
    PRIMARY KEY (item_id, model)
);
CREATE TABLE IF NOT EXISTS profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT DEFAULT '', city TEXT DEFAULT '', preferences TEXT DEFAULT '', analysis TEXT DEFAULT '{}',
    favorite_colors TEXT DEFAULT '[]', avoid_colors TEXT DEFAULT '[]', styles TEXT DEFAULT '[]', fits TEXT DEFAULT '[]'
);
INSERT OR IGNORE INTO profile (id) VALUES (1);
CREATE TABLE IF NOT EXISTS user_photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT, hash TEXT UNIQUE, image TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    occasion TEXT, context TEXT, algorithm TEXT, weather TEXT, params TEXT DEFAULT '{}', duration_ms INTEGER,
    anchor_item_id INTEGER
);
CREATE TABLE IF NOT EXISTS looks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    request_id INTEGER, rank INTEGER, algorithm TEXT, source TEXT DEFAULT 'recommendation',
    occasion TEXT, context TEXT, title TEXT, item_ids TEXT, scores TEXT DEFAULT '{}', reasons TEXT DEFAULT '[]',
    tips TEXT DEFAULT '[]', why TEXT, status TEXT DEFAULT 'shown', saved INTEGER DEFAULT 0, worn_at TEXT
);
CREATE INDEX IF NOT EXISTS looks_status ON looks(status);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    look_id INTEGER, kind TEXT, value REAL, payload TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS arena (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    occasion TEXT, context TEXT, algo_a TEXT, algo_b TEXT, look_a INTEGER, look_b INTEGER, winner TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, target_id INTEGER, status TEXT DEFAULT 'queued',
    stage TEXT, stages TEXT DEFAULT '[]', progress REAL, message TEXT, error TEXT, result TEXT DEFAULT '{}',
    params TEXT DEFAULT '{}', created_at TEXT DEFAULT CURRENT_TIMESTAMP, started_at TEXT, finished_at TEXT
);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status);
CREATE TABLE IF NOT EXISTS model_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    task TEXT, provider TEXT, model TEXT, prompt_version TEXT, ms INTEGER, ok INTEGER, error TEXT
);
CREATE TABLE IF NOT EXISTS compat_models (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    source TEXT, embedder TEXT, n_pos INTEGER, n_neg INTEGER, metrics TEXT DEFAULT '{}', path TEXT,
    active INTEGER DEFAULT 0
);
"""

# v0.1 → v1 column additions (ALTER TABLE is idempotent through the check below).
ITEM_COLUMNS = {
    "review_state": "TEXT DEFAULT 'suggested'", "flags": "TEXT DEFAULT '[]'", "tag_source": "TEXT",
    "confidence": "REAL",
}
PROFILE_COLUMNS = {
    "favorite_colors": "TEXT DEFAULT '[]'", "avoid_colors": "TEXT DEFAULT '[]'", "styles": "TEXT DEFAULT '[]'",
    "fits": "TEXT DEFAULT '[]'",
}


def _connect() -> sqlite3.Connection:
    global _conn, _conn_path
    path = get_settings().paths.db
    if _conn is None or _conn_path != path:
        legacy = path.parent / "wardrobe.db"
        if not path.exists() and legacy.exists():
            legacy.rename(path)  # v0.1 database: migrate in place
        _conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
        _conn_path = path
    return _conn


def reset_connection() -> None:
    global _conn, _conn_path
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn, _conn_path = None, None


@contextmanager
def tx():
    with _lock:
        c = _connect()
        c.execute("BEGIN")
        try:
            yield c
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise


def _columns(c: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}


def init() -> None:
    with _lock:
        c = _connect()
        c.executescript(SCHEMA)
        for table, cols in (("items", ITEM_COLUMNS), ("profile", PROFILE_COLUMNS)):
            have = _columns(c, table)
            for name, decl in cols.items():
                if name not in have:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        # v0.1 statuses and history
        c.execute("UPDATE items SET status='queued' WHERE status IN ('pending','tagging')")
        c.execute("UPDATE items SET review_state='confirmed' WHERE user_edited=1 AND review_state='suggested'")
        c.execute("UPDATE items SET tag_source='vlm' WHERE tag_source IS NULL AND status='ready'")
        if "history" in {r["name"] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}:
            for h in c.execute("SELECT * FROM history WHERE chosen IS NOT NULL").fetchall():
                try:
                    o = json.loads(h["outfits"])[h["chosen"]]
                except (ValueError, IndexError, TypeError):
                    continue
                c.execute("INSERT INTO looks (created_at, algorithm, source, occasion, context, title, item_ids, why, "
                          "status, worn_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                          (h["created_at"], "llm", "migrated", h["occasion"], h["context"], o.get("title"),
                           json.dumps(o.get("item_ids", [])), o.get("why"), "worn", h["created_at"]))
            c.execute("ALTER TABLE history RENAME TO history_v01")


def _decode(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in JSON_FIELDS & d.keys():
        v = d[k]
        if isinstance(v, str):
            try:
                d[k] = json.loads(v) if v else None
            except ValueError:
                pass
    d.pop("vec", None)
    return d


def _encode(v: Any, key: str) -> Any:
    return json.dumps(v) if key in JSON_FIELDS and not isinstance(v, str) else v


def query(sql: str, args: Iterable = ()) -> list[dict]:
    with _lock:
        return [_decode(r) for r in _connect().execute(sql, tuple(args)).fetchall()]


def one(sql: str, args: Iterable = ()) -> dict | None:
    with _lock:
        return _decode(_connect().execute(sql, tuple(args)).fetchone())


def scalar(sql: str, args: Iterable = ()) -> Any:
    with _lock:
        r = _connect().execute(sql, tuple(args)).fetchone()
        return r[0] if r else None


def execute(sql: str, args: Iterable = ()) -> int:
    with tx() as c:
        return c.execute(sql, tuple(args)).lastrowid


def insert(table: str, fields: dict) -> int:
    cols = list(fields)
    vals = [_encode(fields[k], k) for k in cols]
    return execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", vals)


def update(table: str, row_id: int, fields: dict) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    execute(f"UPDATE {table} SET {cols} WHERE id=?", [*(_encode(v, k) for k, v in fields.items()), row_id])


# ---------------------------------------------------------------- vectors
def save_vector(item_id: int, model: str, vec: np.ndarray, style: dict | None = None) -> None:
    v = np.asarray(vec, dtype=np.float32)
    execute("INSERT OR REPLACE INTO item_vectors (item_id, model, dim, vec, style) VALUES (?,?,?,?,?)",
            (item_id, model, int(v.shape[0]), v.tobytes(), json.dumps(style or {})))


def load_vectors(model: str, item_ids: Iterable[int] | None = None) -> dict[int, tuple[np.ndarray, dict]]:
    sql = "SELECT item_id, vec, style FROM item_vectors WHERE model=?"
    with _lock:
        rows = _connect().execute(sql, (model,)).fetchall()
    wanted = set(item_ids) if item_ids is not None else None
    out = {}
    for r in rows:
        if wanted is None or r["item_id"] in wanted:
            out[r["item_id"]] = (np.frombuffer(r["vec"], dtype=np.float32), json.loads(r["style"] or "{}"))
    return out
