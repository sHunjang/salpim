"""비밀번호 확인, 세션, 로그인 시도 제한.

세션 방식을 고른 이유 (대안: JWT):
    로그아웃하거나 비밀번호를 바꾸면 그 즉시 막아야 한다. 세션은 DB에서 지우면 끝나지만,
    JWT는 만료될 때까지 살아 있어서 따로 차단 목록을 만들어야 한다.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from compliance_assistant.db.models import LoginFailure, LoginSession, User, utc_now

SESSION_HOURS = 12
WINDOW = timedelta(minutes=15)
MAX_PER_ACCOUNT_AND_IP = 5
MAX_PER_IP = 30  # 한 곳에서 계정을 바꿔 가며 시도하는 것을 막는다

_hasher = PasswordHasher()  # 기본값이 argon2id다
# 없는 계정일 때도 같은 시간이 걸리게, 아무도 모르는 비밀번호의 해시를 대신 확인한다
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(32))


class TooManyAttempts(Exception):
    """로그인 시도가 너무 많다."""


def normalize_email(email: str) -> str:
    """대소문자만 다른 주소로 두 번 가입하지 못하게 맞춘다."""
    return email.strip().lower()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _token_hash(token: str) -> str:
    # 토큰은 무작위 256비트라 짐작할 수 없으므로, 비밀번호와 달리 빠른 해시로 충분하다
    return hashlib.sha256(token.encode()).hexdigest()


def check_attempts(db: Session, email: str, ip: str) -> None:
    """최근 실패가 많으면 막는다.

    계정만 보고 막으면, 남의 이메일로 일부러 틀려서 그 사람을 잠글 수 있다.
    그래서 "계정 + 접속한 곳"과 "접속한 곳" 두 가지로 센다.
    """
    recent = select(func.count()).where(LoginFailure.ip == ip, LoginFailure.at > utc_now() - WINDOW)
    if (db.scalar(recent) or 0) >= MAX_PER_IP:
        raise TooManyAttempts
    if (db.scalar(recent.where(LoginFailure.email == email)) or 0) >= MAX_PER_ACCOUNT_AND_IP:
        raise TooManyAttempts


def record_failure(db: Session, email: str, ip: str) -> None:
    """실패를 적고, 오래된 기록은 이때 함께 지운다."""
    db.execute(delete(LoginFailure).where(LoginFailure.at < utc_now() - WINDOW))
    db.add(LoginFailure(email=email, ip=ip))
    db.commit()


def clear_failures(db: Session, email: str, ip: str) -> None:
    """맞는 비밀번호를 넣었으면 지난 실패를 지운다. commit은 부르는 쪽이 한다."""
    db.execute(delete(LoginFailure).where(LoginFailure.email == email, LoginFailure.ip == ip))


def authenticate(db: Session, email: str, password: str, ip: str) -> User | None:
    """이메일과 비밀번호가 맞으면 사용자를, 아니면 None을 돌려준다.

    왜 틀렸는지(없는 계정, 틀린 비밀번호, 정지된 계정)는 알려 주지 않는다.
    """
    email = normalize_email(email)
    check_attempts(db, email, ip)
    user = db.scalar(select(User).where(User.email == email))
    correct = verify_password(user.password_hash if user else _DUMMY_HASH, password)
    if user is None or not correct or not user.is_active:
        record_failure(db, email, ip)
        return None
    clear_failures(db, email, ip)
    return user


def create_session(db: Session, user: User) -> str:
    """새 세션을 만들고 쿠키에 넣을 토큰을 돌려준다. 로그인할 때마다 새 토큰을 쓴다."""
    db.execute(delete(LoginSession).where(LoginSession.expires_at < utc_now()))
    token = secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            token_hash=_token_hash(token),
            user_id=user.id,
            expires_at=utc_now() + timedelta(hours=SESSION_HOURS),
        )
    )
    db.commit()
    return token


def user_for_token(db: Session, token: str | None) -> User | None:
    """쿠키의 토큰으로 사용자를 찾는다. 만료됐거나 정지된 계정이면 None."""
    if not token:
        return None
    return db.scalar(
        select(User)
        .join(LoginSession, LoginSession.user_id == User.id)
        .where(
            LoginSession.token_hash == _token_hash(token),
            LoginSession.expires_at > utc_now(),
            User.is_active,
        )
    )


def end_session(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == _token_hash(token)))
        db.commit()


def change_password(db: Session, user: User, new_password: str) -> None:
    """비밀번호를 바꾸고 그 사용자의 세션을 모두 끊는다. 훔친 세션도 함께 끊긴다."""
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    db.commit()
