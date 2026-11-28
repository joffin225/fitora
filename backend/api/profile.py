from __future__ import annotations

from fastapi import APIRouter, File, UploadFile
from fastapi.concurrency import run_in_threadpool

from backend.services import profile

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("")
def get_profile():
    return profile.get()


@router.put("")
def save_profile(fields: dict):
    return profile.save(fields)


@router.post("/photos", status_code=201)
async def add_photos(file: list[UploadFile] = File(...)):
    out = None
    for f in file:
        out = await run_in_threadpool(profile.add_photo, await f.read())
    return out or profile.get()


@router.delete("/photos/{photo_id}")
def delete_photo(photo_id: int):
    return profile.delete_photo(photo_id)


@router.post("/analyze", status_code=202)
def analyze():
    return {"job_id": profile.start_analysis()}
