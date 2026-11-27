"""Demo auth: PBKDF2 passwords, JWT in an httpOnly cookie (so page images load with auth), RBAC."""
from __future__ import annotations

import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import ROLES, SUPER, User
from app.services import audit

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
    # permanent delete (services/removal.purge): rows and files go, the audit trail stays. The super admin only
    "claim.purge": {SUPER},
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


def is_super(user: User | None) -> bool:
    """The testing super admin (settings.superadmin): holds every permission, including ones added later."""
    return bool(user) and user.role == SUPER


def can(user: User, perm: str) -> bool:
    return is_super(user) or user.role in PERMS.get(perm, set())


def require(perm: str):
    def dep(user: User = Depends(current_user)) -> User:
        if not can(user, perm):
            raise HTTPException(403, f"Your role ({ROLES[user.role]}) cannot perform '{perm}'")
        return user
    return dep


def user_perms(user: User) -> list[str]:
    return sorted(p for p in PERMS if can(user, p))


SUPER_ID, SUPER_USERNAME = "U-SUPER", "superadmin"
SUPER_LIMIT = Decimal("999999999.99")


def ensure_super_admin(db: Session) -> str:
    """At startup: the testing super admin exists, active, with SUPERADMIN_PASSWORD, while SUPERADMIN is on; set inactive
    when it is off (or has no password), so its sessions stop working too (current_user checks `active`). Changes are
    audited without the password. The caller commits. Returns what happened, for the log."""
    u = db.get(User, SUPER_ID)
    pw = settings.superadmin_password
    if not (settings.superadmin and pw):
        if u and u.active:
            u.active = False
            audit.record(db, "user.super_admin_off", entity="user", entity_id=u.id, before={"active": True},
                         after={"active": False}, reason="SUPERADMIN is off at startup")
            return "turned off"
        return "off"
    if not u:
        if db.scalars(select(User).where(User.username == SUPER_USERNAME)).first():
            return f"not created: the username {SUPER_USERNAME!r} belongs to another user"
        db.add(User(id=SUPER_ID, username=SUPER_USERNAME, name="Super Admin", role=SUPER, title="Super admin (testing)",
                    password_hash=hash_password(pw), authority_limit=SUPER_LIMIT, active=True))
        audit.record(db, "user.super_admin_on", entity="user", entity_id=SUPER_ID,
                     after={"username": SUPER_USERNAME, "role": SUPER, "active": True}, reason="SUPERADMIN is on at startup")
        return "created"
    changed: dict[str, object] = {}
    if not check_password(pw, u.password_hash):
        u.password_hash, changed["password"] = hash_password(pw), "changed"
    for attr, want in (("active", True), ("role", SUPER), ("username", SUPER_USERNAME), ("authority_limit", SUPER_LIMIT)):
        if getattr(u, attr) != want:
            setattr(u, attr, want)
            changed[attr] = str(want)
    if changed:
        audit.record(db, "user.super_admin_on", entity="user", entity_id=u.id, after=changed, reason="SUPERADMIN is on at startup")
    return "updated" if changed else "ready"
