from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import FileResponse

from backend import db
from backend.core.config import get_settings
from backend.core.errors import NotFound
from backend.services import jobs, system, weather
from backend.services.recommend import load_profile

public_router = APIRouter(tags=["system"])
router = APIRouter(tags=["system"])


@public_router.get("/healthz")
def healthz():
    return {"ok": True}


@router.get("/system/health")
def health():
    return system.health()


@router.get("/system/stats")
def stats():
    return system.stats()


@router.get("/system/settings")
def get_settings_view():
    return system.settings_view()


@router.put("/system/settings")
def put_settings(changes: dict):
    return system.update_settings(changes)


@router.get("/weather")
def today_weather():
    s = get_settings()
    return weather.today(load_profile().get("city", "")) if s.weather.enabled else None


@router.get("/jobs")
def list_jobs(limit: int = 20, kind: str | None = None):
    if kind:
        return db.query("SELECT * FROM jobs WHERE kind=? ORDER BY id DESC LIMIT ?", (kind, limit))
    return db.query("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,))


@router.get("/jobs/{job_id}")
def get_job(job_id: int):
    return jobs.get(job_id)


@router.post("/jobs/{job_id}/retry", status_code=202)
def retry_job(job_id: int):
    return {"job_id": jobs.retry(job_id)}


@router.get("/media/{kind}/{name}")
def media(kind: str, name: str):
    """Photos are served only through the API, so a password (when set) protects them too."""
    s = get_settings()
    base = {"img": s.paths.images, "thumb": s.paths.thumbs}.get(kind)
    if base is None or "/" in name or ".." in name:
        raise NotFound("Not found")
    path = base / name
    if not path.is_file():
        raise NotFound("Image not found")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})
