"""Admin > Modules (modules-v1): which modules and switches are on, where each value comes from, and changing them.

Reading the state is open to any signed-in user (a screen can hide what is off); listing the details and changing a
switch needs admin.manage, like the rest of Admin. Every change writes an audit_events row ("module.switch").
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.system import same_origin
from app.db import get_db
from app.models import User
from app.modules import registry
from app.services.auth import current_user, require

router = APIRouter(prefix="/api", tags=["modules"])


class Choice(BaseModel):
    value: str | None = Field(default=None, max_length=20)  # None: clear the choice (backend/.env decides again)
    reason: str | None = Field(default=None, max_length=500)


@router.get("/modules")
def modules_state(user: User = Depends(current_user)):
    return registry.state()


@router.get("/admin/modules")
def modules_admin(user: User = Depends(require("admin.manage"))):
    return registry.view()


@router.put("/admin/modules/{key}")
def modules_set(key: str, body: Choice, request: Request, db: Session = Depends(get_db),
                user: User = Depends(require("admin.manage"))):
    same_origin(request)
    try:
        change = registry.choose(db, user, key, body.value, body.reason)
    except KeyError:
        raise HTTPException(404, f"No module or switch named {key}") from None
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    db.commit()
    changed = registry.apply(db)
    return {**registry.view(), "change": change, "changed": changed}
