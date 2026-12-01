from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import user_view
from app.config import settings
from app.db import get_db
from app.models import User
from app.services import audit
from app.services.auth import COOKIE, check_password, current_user, make_token, role_label

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Login(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    u = db.scalars(select(User).where(User.username == body.username.strip().lower())).first()
    if not u or not u.active or not check_password(body.password, u.password_hash):
        audit.record(db, "auth.login_failed", actor=body.username[:60], reason="bad credentials")
        db.commit()
        raise HTTPException(401, "Wrong username or password")
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, make_token(u), httponly=True, samesite="lax", secure=secure,
                        max_age=settings.token_hours * 3600, path="/")
    audit.record(db, "auth.login", user=u)
    db.commit()
    return user_view(u)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_view(user)


@router.get("/demo-users")
def demo_users(db: Session = Depends(get_db)):
    """Usernames and roles for the demo login picker (never passwords)."""
    return [{"username": u.username, "name": u.name, "role": u.role, "role_label": role_label(u.role), "title": u.title}
            for u in db.scalars(select(User).where(User.active.is_(True)).order_by(User.id))]
