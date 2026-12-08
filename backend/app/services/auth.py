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
from app.models import LEGACY_STAGE, ROLES, SUPER, User
from app.services import audit

COOKIE = "pcr_session"
# PRD v2.1 §4: Leadership and Adjuster share every claim-level capability. Leadership alone sees the portfolio
# dashboard and gives the FINAL settlement approval (the user's rule, 29 Nov); every other approval level is open to
# either role, bounded by the user's own authority limit (services/settlement). Platform administration is not a
# claims-app role: the testing super admin holds admin.manage / claim.purge.
SHARED = {"leadership", "adjuster"}
LEAD = {"leadership"}
PERMS: dict[str, set[str]] = {
    "claim.view": SHARED,
    "claim.create": SHARED,
    "document.upload": SHARED,
    "intake.review": SHARED,
    "icr.review": SHARED,
    "coverage.review": SHARED,  # v1 name, kept so older call sites keep working: part of icr.review now
    "adjuster.review": SHARED,
    "estimate.review": SHARED,
    "financial.review": SHARED,
    "sol.review": SHARED,
    "settlement.recommend": SHARED,
    "settlement.approve": SHARED,  # intermediate approval levels; authority limit and segregation still apply
    "settlement.final_approve": LEAD,
    "payment.record": SHARED,
    "claim.close": SHARED,
    "claim.reopen": SHARED,
    "claim.hold": SHARED,
    "claim.disposition": SHARED,  # confirm / change the eligibility disposition (PRD §6.4)
    "claim.remove": SHARED,  # and restore
    "job.retry": SHARED,
    "audit.view": SHARED,
    "audit.export": SHARED,
    "portfolio.view": LEAD,
    "admin.manage": set(),  # super admin only (platform operations)
    # permanent delete (services/removal.purge): rows and files go, the audit trail stays. The super admin only
    "claim.purge": {SUPER},
}
STAGE_PERM = {"intake": "intake.review", "initial_review": "icr.review", "adjuster": "adjuster.review",
              "estimate": "estimate.review", "supporting": "financial.review", "sol": "sol.review",
              "settlement": "settlement.recommend"}
STAGE_PERM.update({old: STAGE_PERM[new] for old, new in LEGACY_STAGE.items()})  # old keys on old rows never throw


def role_label(role: str | None) -> str:
    return ROLES.get(role or "", (role or "").replace("_", " ").title() or "Unknown")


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
            raise HTTPException(403, f"Your role ({role_label(user.role)}) cannot perform '{perm}'")
        return user
    return dep


def user_perms(user: User) -> list[str]:
    return sorted(p for p in PERMS if can(user, p))


SUPER_ID, SUPER_USERNAME = "U-SUPER", "superadmin"
TEST_ID, TEST_USERNAME = "U-TEST", "test"
SUPER_LIMIT = Decimal("999999999.99")


def ensure_super_admin(db: Session) -> str:
    """At startup: the testing super admin exists, active, with SUPERADMIN_PASSWORD, while SUPERADMIN is on; set inactive
    when it is off (or has no password), so its sessions stop working too (current_user checks `active`). Changes are
    audited without the password. The caller commits. Returns what happened, for the log."""
    return _ensure_super(db, SUPER_ID, SUPER_USERNAME, "Super Admin", "Super admin (testing)", settings.superadmin_password)


def ensure_test_admin(db: Session) -> str:
    """The quick demo login (8 Dec 2026, user: "give me a demo login ... test ... and it has all the controls"): the
    username "test" with every super admin power, its password TESTADMIN_PASSWORD in backend/.env. Same switch as the
    super admin: SUPERADMIN=off, or no password, turns it off at the next start. Otherwise as ensure_super_admin."""
    return _ensure_super(db, TEST_ID, TEST_USERNAME, "Test Admin", "Demo login (testing)", settings.testadmin_password)


def _ensure_super(db: Session, uid: str, username: str, name: str, title: str, pw: str) -> str:
    u = db.get(User, uid)
    if not (settings.superadmin and pw):
        if u and u.active:
            u.active = False
            audit.record(db, "user.super_admin_off", entity="user", entity_id=u.id, before={"active": True},
                         after={"active": False}, reason="SUPERADMIN is off at startup")
            return "turned off"
        return "off"
    if not u:
        if db.scalars(select(User).where(User.username == username)).first():
            return f"not created: the username {username!r} belongs to another user"
        db.add(User(id=uid, username=username, name=name, role=SUPER, title=title,
                    password_hash=hash_password(pw), authority_limit=SUPER_LIMIT, active=True))
        audit.record(db, "user.super_admin_on", entity="user", entity_id=uid,
                     after={"username": username, "role": SUPER, "active": True}, reason="SUPERADMIN is on at startup")
        return "created"
    changed: dict[str, object] = {}
    if not check_password(pw, u.password_hash):
        u.password_hash, changed["password"] = hash_password(pw), "changed"
    for attr, want in (("active", True), ("role", SUPER), ("username", username), ("authority_limit", SUPER_LIMIT)):
        if getattr(u, attr) != want:
            setattr(u, attr, want)
            changed[attr] = str(want)
    if changed:
        audit.record(db, "user.super_admin_on", entity="user", entity_id=u.id, after=changed, reason="SUPERADMIN is on at startup")
    return "updated" if changed else "ready"
