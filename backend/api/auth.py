from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from backend.core import security
from backend.core.errors import AppError

router = APIRouter(prefix="/auth", tags=["auth"])


class Login(BaseModel):
    password: str


@router.get("/status")
def status(request: Request):
    return {"auth_required": security.auth_required(), "authenticated": security.is_authenticated(request)}


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    ip = request.client.host if request.client else "?"
    security.throttle(ip)
    if not security.check_password(body.password):
        security.record_failure(ip)
        raise AppError("Wrong password", code="wrong_password", status_code=401)
    token, max_age = security.make_token()
    response.set_cookie(security.COOKIE, token, max_age=max_age, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https")
    return {"ok": True}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(security.COOKIE)
    return {"ok": True}
