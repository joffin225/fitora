from __future__ import annotations

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from backend import db
from backend.core.config import get_settings
from backend.services import jobs, lab, learning, recommend

router = APIRouter(prefix="/lab", tags=["algorithm lab"])


class ArenaReq(BaseModel):
    occasion: str = "casual"
    context: str = Field("", max_length=500)


class Vote(BaseModel):
    winner: str


class Train(BaseModel):
    source: str = "feedback"   # feedback | distill | all
    contexts: int = 10


@router.get("/algorithms")
def algorithms():
    return {"algorithms": recommend.ALGORITHMS, "default": get_settings().recommend.algorithm}


@router.post("/arena")
async def arena(req: ArenaReq):
    return await run_in_threadpool(lab.arena_start, req.occasion, req.context)


@router.post("/arena/{arena_id}/vote")
def vote(arena_id: int, body: Vote):
    return lab.arena_vote(arena_id, body.winner)


@router.get("/leaderboard")
def leaderboard():
    return lab.leaderboard()


@router.post("/evaluate")
async def evaluate(body: dict | None = None):
    body = body or {}
    return await run_in_threadpool(lab.evaluate, body.get("weights"), body.get("ablate", True))


@router.get("/weights")
def get_weights():
    s = get_settings()
    return {"weights": vars(s.recommend.weights), "diversity_lambda": s.recommend.diversity_lambda}


@router.put("/weights")
def put_weights(weights: dict):
    return {"weights": lab.set_weights(weights)}


@router.get("/models")
def compat_models():
    return {"models": learning.models(),
            "jobs": db.query("SELECT * FROM jobs WHERE kind IN ('train_compat','distill','train_preference') "
                             "ORDER BY id DESC LIMIT 5")}


@router.post("/train", status_code=202)
def train(body: Train):
    if body.source == "distill":
        return {"job_id": jobs.enqueue("distill", params={"contexts": body.contexts})}
    return {"job_id": jobs.enqueue("train_compat", params={"source": body.source})}


@router.post("/models/{model_id}/activate")
def activate(model_id: int, body: dict | None = None):
    learning.activate(model_id, (body or {}).get("active", True))
    return {"models": learning.models()}
