"""Demo auth: PBKDF2 passwords, JWT in an httpOnly cookie (so page images load with auth), RBAC."""
from __future__ import annotations

import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import ROLES, User

COOKIE = "pcr_session"
ALL = set(ROLES)
PERMS: dict[str, set[str]] = {
    "claim.view": ALL,
    "claim.create": {"claims_handler", "claims_examiner", "administrator"},
    "document.upload": {"claims_handler", "claims_adjuster", "claims_examiner"},
    "intake.review": {"claims_handler", "claims_examiner"},
    "adjuster.review": {"claims_adjuster", "claims_examiner"},
    "coverage.review": {"claims_examiner"},
    "estimate.review": {"claims_examiner", "claims_adjuster"},
    "financial.review": {"finance_reviewer", "claims_examiner"},
    "settlement.recommend": {"claims_examiner"},
    "settlement.approve": {"claims_manager"},
    "payment.record": {"finance_reviewer"},
    "claim.close": {"claims_examiner", "claims_manager"},
    "claim.reopen": {"claims_manager"},
    "claim.hold": {"claims_examiner", "claims_manager"},
    "claim.remove": {"claims_handler", "claims_examiner", "claims_manager", "administrator"},  # and restore
    "job.retry": {"claims_handler", "claims_examiner", "administrator"},
    "admin.manage": {"administrator"},
    "audit.export": {"auditor", "claims_manager", "administrator"},
}
STAGE_PERM = {"intake": "intake.review", "initial_review": "intake.review", "coverage": "coverage.review",
              "adjuster": "adjuster.review", "estimate": "estimate.review", "financials": "financial.review",
              "settlement": "settlement.recommend", "closure": "claim.close"}


def hash_password(pw: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000)
    return f"pbkdf2${salt.hex()}${h.hex()}"


def check_password(pw: str, stored: str) -> bool:
    try:
        _, salt, h = stored.split("$")
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(pw, bytes.fromhex(salt)).split("$")[2], h)


def make_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.token_hours)
    return jwt.encode({"sub": user.id, "role": user.role, "exp": exp}, settings.app_secret, algorithm="HS256")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    tok = request.cookies.get(COOKIE)
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        tok = auth[7:]
    if not tok:
        raise HTTPException(401, "Not signed in")
    try:
        data = jwt.decode(tok, settings.app_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired") from None
    user = db.get(User, data["sub"])
    if not user or not user.active:
        raise HTTPException(401, "Unknown user")
    return user


def can(user: User, perm: str) -> bool:
    return user.role in PERMS.get(perm, set())


def require(perm: str):
    def dep(user: User = Depends(current_user)) -> User:
        if not can(user, perm):
            raise HTTPException(403, f"Your role ({ROLES[user.role]}) cannot perform '{perm}'")
        return user
    return dep


def user_perms(user: User) -> list[str]:
    return sorted(p for p, roles in PERMS.items() if user.role in roles)
