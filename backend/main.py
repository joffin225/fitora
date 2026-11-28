"""Fitora API + web app.   Run:  scripts/run_local.sh   (or  uvicorn backend.main:app)"""
from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles

from backend import db
from backend.api import auth, items, lab, looks, profile, system
from backend.core.config import ROOT_DIR, get_settings
from backend.core.errors import install_error_handlers
from backend.core.security import require_auth
from backend.services import jobs
from backend.services import learning as _learning  # noqa: F401  (registers job handlers)
from backend.services import profile as _profile  # noqa: F401
from backend.services import wardrobe
from backend.version import APP_NAME, VERSION

log = logging.getLogger("fitora")


def startup() -> None:
    s = get_settings()
    logging.basicConfig(level=s.app.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    db.init()
    n = jobs.recover()
    if n:
        log.warning("Recovered %d interrupted job(s)", n)
    for it in db.query("SELECT id FROM items WHERE status IN ('queued','processing')"):
        jobs.enqueue("process_item", it["id"])
    wardrobe.ensure_vectors()
    if not os.environ.get("FITORA_NO_WORKER"):
        jobs.start()
        threading.Thread(target=_warm_up, daemon=True, name="fitora-warmup").start()


def _warm_up() -> None:
    """Load the embedding model in the background so the first recommendation is fast."""
    try:
        from ai.vision.embedders import get_embedder

        s = get_settings()
        get_embedder(s.vision.embedder, s.vision.device)
    except Exception as e:  # noqa: BLE001
        log.warning("embedding model not loaded yet: %s", e)


@asynccontextmanager
async def lifespan(_: FastAPI):
    startup()
    yield


app = FastAPI(title=f"{APP_NAME} API", version=VERSION, lifespan=lifespan,
              description="Local-first AI outfit recommendations: wardrobe understanding, compatibility, "
                          "personalised hybrid ranking and an algorithm lab.")
install_error_handlers(app)

# The web app only loads its own files: no CDNs, no third-party requests.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "connect-src 'self'; font-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if not request.url.path.startswith(("/docs", "/redoc")):
        response.headers.setdefault("Content-Security-Policy", CSP)
    return response


secured = [Depends(require_auth)]
app.include_router(system.public_router)
app.include_router(auth.router)
for r in (system.router, items.router, profile.router, looks.router, lab.router):
    app.include_router(r, dependencies=secured)

WEB_DIR = ROOT_DIR / "web"
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
