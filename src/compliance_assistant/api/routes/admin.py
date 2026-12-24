"""관리자 화면이 쓰는 API. 모든 주소가 관리자만 통과시킨다.

사용자가 남긴 질문과 점검 결과는 관리자에게도 보여 주지 않는다. 운영에 필요 없기 때문이다.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from compliance_assistant.api.deps import AdminUser, Db, admin_user
from compliance_assistant.db.models import AuditLog, User
from compliance_assistant.security.admin import AdminError, update_user

# 라우터 전체에 걸어 두면, 새 주소를 더할 때 확인을 빠뜨려도 막힌다
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(admin_user)])

Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: str
    is_active: bool
    must_change_password: bool
    created_at: datetime


class UserChange(BaseModel):
    model_config = ConfigDict(extra="forbid")  # 모르는 칸은 조용히 버리지 않고 거부한다

    role: Literal["user", "admin"] | None = None
    is_active: bool | None = None


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    at: datetime
    actor_id: uuid.UUID | None
    action: str
    target_id: uuid.UUID | None
    detail: dict[str, Any]


@router.get("/users")
def list_users(db: Db, limit: Limit = 50, offset: Offset = 0) -> list[AdminUserOut]:
    rows = db.scalars(select(User).order_by(User.created_at, User.id).limit(limit).offset(offset))
    return [AdminUserOut.model_validate(u) for u in rows]


@router.patch("/users/{user_id}")
def change_user(user_id: uuid.UUID, body: UserChange, actor: AdminUser, db: Db) -> AdminUserOut:
    try:
        user = update_user(db, actor, user_id, role=body.role, is_active=body.is_active)
    except AdminError as e:
        raise HTTPException(409, str(e)) from None
    if user is None:
        raise HTTPException(404, "사용자를 찾을 수 없습니다")
    return AdminUserOut.model_validate(user)


@router.get("/audit")
def list_audit(db: Db, limit: Limit = 50, offset: Offset = 0) -> list[AuditOut]:
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit).offset(offset))
    return [AuditOut.model_validate(a) for a in rows]
