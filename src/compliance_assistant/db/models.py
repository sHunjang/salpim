"""데이터베이스 표: 사용자, 로그인 세션, 로그인 실패 기록, 사용자의 기록, 감사 로그."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

ROLES = ("user", "admin")


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class User(Base):
    """사용자. 비밀번호는 원문이 아니라 argon2id 해시만 저장한다."""

    __tablename__ = "users"
    # 코드에 실수가 있어도 DB가 이상한 권한 값을 거부한다
    __table_args__ = (CheckConstraint("role IN ('user', 'admin')", name="role_known"),)

    # 순서대로 늘어나는 번호 대신 무작위 값을 쓴다. 남의 번호를 짐작하기 어렵다
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10), default="user", server_default="user")
    is_active: Mapped[bool] = mapped_column(default=True)
    must_change_password: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class LoginSession(Base):
    """로그인 세션. 토큰 원문은 쿠키에만 있고 DB에는 해시만 있다. DB가 새도 로그인할 수 없다."""

    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginFailure(Base):
    """로그인 실패 기록. 시도 횟수를 제한하는 데만 쓴다."""

    __tablename__ = "login_failures"
    __table_args__ = (Index("ix_failures_ip_at", "ip", "at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254))
    ip: Mapped[str] = mapped_column(String(45))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Record(Base):
    """사용자가 남긴 질의응답이나 문서 점검 결과. 주인만 볼 수 있다."""

    __tablename__ = "records"
    __table_args__ = (Index("ix_records_owner_at", "owner_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))  # qa, decision, privacy_policy, ai_check
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AuditLog(Base):
    """누가 언제 어떤 관리 작업을 했는지. 이메일·비밀번호·기록 내용은 적지 않는다.

    사용자 표와 외래 키로 묶지 않는다. 사용자가 지워져도 기록은 남아야 하기 때문이다.
    """

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    actor_id: Mapped[uuid.UUID | None]  # CLI로 한 작업은 None
    action: Mapped[str] = mapped_column(String(40))
    target_id: Mapped[uuid.UUID | None]
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
