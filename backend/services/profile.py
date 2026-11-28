"""Your profile: photos, AI style analysis (a background job), and explicit preferences."""
from __future__ import annotations

from ai.llm.factory import get_llm
from ai.prompts.loader import load as load_prompt
from backend import db
from backend.core.errors import AppError
from backend.services import images, jobs

PERSON_SCHEMA = {
    "type": "object",
    "properties": {
        "skin_tone": {"type": "string"}, "undertone": {"type": "string", "enum": ["warm", "cool", "neutral", "unclear"]},
        "hair": {"type": "string"}, "build": {"type": "string"}, "height_impression": {"type": "string"},
        "current_style": {"type": "string"}, "flattering_colors": {"type": "array", "items": {"type": "string"}},
        "colors_to_use_carefully": {"type": "array", "items": {"type": "string"}},
        "fit_advice": {"type": "array", "items": {"type": "string"}}, "summary": {"type": "string"},
    },
    "required": ["skin_tone", "undertone", "hair", "build", "height_impression", "current_style", "flattering_colors",
                 "colors_to_use_carefully", "fit_advice", "summary"],
}
LIST_FIELDS = ("favorite_colors", "avoid_colors", "styles", "fits")


def get() -> dict:
    p = db.one("SELECT * FROM profile WHERE id=1")
    job = db.one("SELECT id, status, error FROM jobs WHERE kind='analyze_profile' ORDER BY id DESC LIMIT 1")
    return {"profile": p, "photos": db.query("SELECT * FROM user_photos ORDER BY id"), "analysis_job": job}


def save(fields: dict) -> dict:
    clean = {k: (v or "").strip() for k, v in fields.items() if k in ("name", "city", "preferences")}
    for k in LIST_FIELDS:
        if k in fields:
            clean[k] = [str(x).strip() for x in fields[k] or [] if str(x).strip()][:20]
    db.update("profile", 1, clean)
    return get()


def add_photo(data: bytes) -> dict:
    h = images.file_hash(data)
    if not db.one("SELECT id FROM user_photos WHERE hash=?", (h,)):
        _, name = images.ingest(data, "me")
        db.insert("user_photos", {"hash": h, "image": name})
    return get()


def delete_photo(photo_id: int) -> dict:
    ph = db.one("SELECT * FROM user_photos WHERE id=?", (photo_id,))
    if ph:
        db.execute("DELETE FROM user_photos WHERE id=?", (photo_id,))
        images.delete_files(ph["image"])
    return get()


def start_analysis() -> int:
    if not db.query("SELECT id FROM user_photos LIMIT 1"):
        raise AppError("Add at least one photo of yourself first.", code="no_photos")
    return jobs.enqueue("analyze_profile")


@jobs.handler("analyze_profile", ["analyze"])
def analyze(job: dict, rep: jobs.Reporter) -> dict:
    photos = db.query("SELECT * FROM user_photos ORDER BY id DESC LIMIT 3")
    p = load_prompt("style_profile")
    result = rep.run_stage("analyze", lambda: get_llm().generate_json(
        p["user"], PERSON_SCHEMA, images=[images.for_model(ph["image"]) for ph in photos], temperature=0.2))
    db.update("profile", 1, {"analysis": result})
    return {"photos_used": len(photos)}
