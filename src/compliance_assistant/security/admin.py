"""관리자 작업: 슈퍼유저 만들기, 권한 변경, 계정 정지. 모두 감사 로그를 남긴다."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from compliance_assistant.db.models import AuditLog, LoginSession, User
from compliance_assistant.security.auth import hash_password, normalize_email

_SUPERUSER_LOCK = 330033  # 이 작업만의 잠금 번호. 값 자체에 뜻은 없다


class AdminError(Exception):
    """할 수 없는 관리 작업. 메시지는 사용자에게 보여 줘도 된다."""


def write_audit(
    db: Session,
    actor_id: uuid.UUID | None,
    action: str,
    target_id: uuid.UUID | None = None,
    **detail: Any,
) -> None:
    """감사 로그를 더한다. commit은 부르는 쪽이 한다.

    작업과 기록이 한 묶음으로 저장되므로, 작업만 되고 기록이 빠지는 일이 없다.
    """
    db.add(AuditLog(actor_id=actor_id, action=action, target_id=target_id, detail=detail))


def create_superuser(db: Session, email: str, password: str) -> User:
    """첫 관리자를 만든다. 관리자가 한 명이라도 있으면 거부한다."""
    # 두 번 동시에 실행해도 하나만 만들어지게, 앞의 작업이 끝날 때까지 기다린다
    db.execute(text("SELECT pg_advisory_xact_lock(:n)"), {"n": _SUPERUSER_LOCK})
    if db.scalar(select(func.count()).where(User.role == "admin")):
        raise AdminError("관리자가 이미 있습니다. 이 명령은 처음 한 번만 쓸 수 있습니다")
    email = normalize_email(email)
    if db.scalar(select(User.id).where(User.email == email)):
        raise AdminError("이미 가입된 이메일입니다. 다른 이메일을 쓰세요")
    user = User(
        email=email,
        password_hash=hash_password(password),
        role="admin",
        must_change_password=True,  # 첫 로그인 때 바꾸게 한다
    )
    db.add(user)
    db.flush()  # id를 받아야 감사 로그에 적을 수 있다
    write_audit(db, None, "superuser.create", user.id)
    db.commit()
    return user


def update_user(
    db: Session,
    actor: User,
    target_id: uuid.UUID,
    *,
    role: str | None = None,
    is_active: bool | None = None,
) -> User | None:
    """권한이나 정지 상태를 바꾼다. 없는 사용자면 None.

    자기 자신은 바꿀 수 없다. 그래서 관리자가 실수로 0명이 되는 일이 없다.
    """
    if target_id == actor.id:
        raise AdminError("자기 자신의 권한이나 상태는 바꿀 수 없습니다")
    # 두 관리자가 동시에 서로의 권한을 빼면 0명이 된다. 관리자 줄을 잠그고 다시 확인한다.
    # id 순서로 잠가야 두 작업이 서로를 기다리며 멈추지 않는다
    admins = db.scalars(
        select(User)
        .where((User.role == "admin") | (User.id == target_id))
        .order_by(User.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    if not any(u.id == actor.id and u.role == "admin" and u.is_active for u in admins):
        raise AdminError("관리자 권한이 없습니다")
    target = next((u for u in admins if u.id == target_id), None)
    if target is None:
        return None

    changes: dict[str, Any] = {}
    if role is not None and role != target.role:
        changes["role"] = [target.role, role]
        target.role = role
    if is_active is not None and is_active != target.is_active:
        changes["is_active"] = [target.is_active, is_active]
        target.is_active = is_active
    if changes:
        # 바뀐 권한으로 다시 로그인하게 한다
        db.execute(delete(LoginSession).where(LoginSession.user_id == target.id))
        write_audit(db, actor.id, "user.update", target.id, **changes)
    db.commit()
    return target
