from __future__ import annotations

from fastapi import APIRouter, File, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from backend.services import recommend, wardrobe

router = APIRouter(prefix="/items", tags=["wardrobe"])


class Patch(BaseModel):
    fields: dict


@router.get("")
def list_items():
    return wardrobe.list_items()


@router.get("/review")
def review_queue():
    return wardrobe.review_queue()


@router.post("/upload", status_code=201)
async def upload(file: list[UploadFile] = File(...)):
    added, skipped = [], 0
    for f in file:
        item = await run_in_threadpool(wardrobe.add_photo, await f.read(), f.filename or "upload")
        if item:
            added.append(item)
        else:
            skipped += 1
    return {"added": len(added), "skipped": skipped, "items": added}


@router.post("/import-folder")
async def import_folder():
    return await run_in_threadpool(wardrobe.import_folder)


@router.post("/confirm-clean")
def confirm_clean():
    return {"confirmed": wardrobe.confirm_clean()}


@router.post("/retry-errors")
def retry_errors():
    return {"retried": wardrobe.retry_errors()}


@router.get("/{item_id}")
def get_item(item_id: int):
    it = wardrobe.get_item(item_id)
    it["flag_text"] = [wardrobe.FLAG_TEXT.get(f, f) for f in it.get("flags") or []]
    return it


@router.patch("/{item_id}")
def edit(item_id: int, body: Patch):
    return wardrobe.edit(item_id, body.fields)


@router.post("/{item_id}/confirm")
def confirm(item_id: int):
    return wardrobe.confirm(item_id)


@router.post("/{item_id}/retag", status_code=202)
def retag(item_id: int):
    return {"job_id": wardrobe.retag(item_id)}


@router.delete("/{item_id}")
def delete(item_id: int):
    wardrobe.delete(item_id)
    return {"ok": True}


@router.get("/{item_id}/similar")
async def similar(item_id: int):
    return await run_in_threadpool(wardrobe.similar, item_id)


@router.post("/{item_id}/complete")
async def complete_the_look(item_id: int, body: dict | None = None):
    body = body or {}
    it = wardrobe.get_item(item_id)
    occasion = body.get("occasion") or next(iter(it.get("occasions") or []), "casual")
    return await run_in_threadpool(lambda: recommend.recommend(occasion, body.get("context", ""), anchor_id=item_id,
                                                               algorithm="hybrid", source="complete"))
