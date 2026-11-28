from __future__ import annotations

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from backend import db
from backend.services import learning, recommend

router = APIRouter(prefix="/looks", tags=["looks"])


class RecRequest(BaseModel):
    occasion: str = "casual"
    context: str = Field("", max_length=1000)
    algorithm: str | None = None
    exclude_ids: list[int] = []


class Feedback(BaseModel):
    kind: str
    payload: dict = {}


class Replace(BaseModel):
    item_id: int
    new_item_id: int


@router.post("/recommend")
async def recommend_looks(req: RecRequest):
    return await run_in_threadpool(lambda: recommend.recommend(req.occasion, req.context, algorithm=req.algorithm,
                                                               exclude_ids=req.exclude_ids))


@router.get("")
def list_looks(view: str = "worn", limit: int = 60):
    where = {"worn": "status='worn'", "saved": "saved=1", "liked": "status IN ('liked','worn') OR saved=1",
             "all": "source IN ('recommendation','replacement','complete','migrated')"}.get(view, "status='worn'")
    rows = db.query(f"SELECT id FROM looks WHERE {where} ORDER BY IFNULL(worn_at, created_at) DESC LIMIT ?", (limit,))
    return [recommend.look(r["id"]) for r in rows]


@router.get("/{look_id}")
def get_look(look_id: int):
    return recommend.look(look_id)


@router.post("/{look_id}/feedback")
def feedback(look_id: int, body: Feedback):
    return learning.feedback(look_id, body.kind, body.payload)


@router.get("/{look_id}/alternatives")
async def alternatives(look_id: int, item_id: int):
    return await run_in_threadpool(recommend.alternatives, look_id, item_id)


@router.post("/{look_id}/replace")
async def replace(look_id: int, body: Replace):
    return await run_in_threadpool(learning.replace, look_id, body.item_id, body.new_item_id)
