"""데이터베이스 표: 사용자, 로그인 세션, 로그인 실패 기록."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String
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
