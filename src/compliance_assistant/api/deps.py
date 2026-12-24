"""여러 라우트가 함께 쓰는 부품: DB 연결과 로그인 확인."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from compliance_assistant.db.models import User
from compliance_assistant.security.auth import user_for_token

COOKIE = "session"


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.sessionmaker() as db:
        yield db


Db = Annotated[Session, Depends(get_db)]


def signed_in_user(request: Request, db: Db) -> User:
    """로그인한 사용자. 비밀번호를 바꿔야 하는 사람도 통과하므로 계정 관리에만 쓴다."""
    user = user_for_token(db, request.cookies.get(COOKIE))
    if user is None:
        raise HTTPException(401, "로그인이 필요합니다")
    return user


SignedIn = Annotated[User, Depends(signed_in_user)]


def current_user(user: SignedIn) -> User:
    """일반 기능에 쓰는 로그인 확인. 처음 받은 비밀번호를 바꾸기 전에는 막는다."""
    if user.must_change_password:
        raise HTTPException(403, "비밀번호를 먼저 바꿔야 합니다")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
