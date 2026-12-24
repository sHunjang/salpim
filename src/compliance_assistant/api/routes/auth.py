"""가입, 로그인, 로그아웃, 비밀번호 변경."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.exc import IntegrityError

from compliance_assistant.api.deps import COOKIE, Db, SignedIn, client_ip
from compliance_assistant.db.models import User
from compliance_assistant.security import auth

router = APIRouter(prefix="/auth", tags=["auth"])

Email = Annotated[str, Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
# SecretStr: 로그나 오류에 찍혀도 값이 ***로 나온다. 길이 상한은 아주 긴 값으로 서버를
# 바쁘게 만드는 것을 막는다
NewPassword = Annotated[SecretStr, Field(min_length=12, max_length=128)]
AnyPassword = Annotated[SecretStr, Field(max_length=128)]


class SignupIn(BaseModel):
    """가입 정보. role 칸이 없으므로 요청에 admin을 넣어도 버려진다."""

    email: Email
    password: NewPassword


class LoginIn(BaseModel):
    email: Email
    password: AnyPassword


class PasswordIn(BaseModel):
    current_password: AnyPassword
    new_password: NewPassword


class UserOut(BaseModel):
    """밖으로 보내는 사용자 정보. 비밀번호 해시는 칸 자체가 없다."""

    email: str
    role: str
    must_change_password: bool


def _user_out(user: User) -> UserOut:
    return UserOut(email=user.email, role=user.role, must_change_password=user.must_change_password)


@router.post("/signup", status_code=201)
def signup(body: SignupIn, db: Db) -> UserOut:
    """가입한다. 권한은 항상 user다."""
    user = User(
        email=auth.normalize_email(body.email),
        password_hash=auth.hash_password(body.password.get_secret_value()),
        role="user",
        must_change_password=False,
    )
    db.add(user)
    try:
        db.commit()  # 먼저 조회하지 않고 DB의 중복 금지에 맡긴다. 동시에 가입해도 안전하다
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "가입할 수 없는 이메일입니다") from None
    return _user_out(user)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Db) -> UserOut:
    ip = client_ip(request)
    try:
        user = auth.authenticate(db, body.email, body.password.get_secret_value(), ip)
    except auth.TooManyAttempts:
        raise HTTPException(429, "로그인 시도가 너무 많습니다. 15분 뒤 다시 해 주세요") from None
    if user is None:
        raise HTTPException(401, "이메일 또는 비밀번호가 맞지 않습니다")
    out = _user_out(user)
    response.set_cookie(
        COOKIE,
        auth.create_session(db, user),
        max_age=auth.SESSION_HOURS * 3600,
        httponly=True,  # 화면의 스크립트가 쿠키를 읽지 못한다
        secure=request.app.state.settings.cookie_secure,
        samesite="lax",  # 다른 사이트에서 보낸 POST에는 쿠키가 붙지 않는다
    )
    return out


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Db) -> None:
    auth.end_session(db, request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE)


@router.get("/me")
def me(user: SignedIn) -> UserOut:
    return _user_out(user)


@router.post("/password", status_code=204)
def change_password(
    body: PasswordIn, user: SignedIn, request: Request, response: Response, db: Db
) -> None:
    """비밀번호를 바꾼다. 모든 기기에서 로그아웃되므로 다시 로그인해야 한다."""
    ip = client_ip(request)
    try:  # 훔친 세션으로 비밀번호를 계속 맞혀 보지 못하게, 로그인과 같은 횟수로 막는다
        auth.check_attempts(db, user.email, ip)
    except auth.TooManyAttempts:
        raise HTTPException(429, "시도가 너무 많습니다. 15분 뒤 다시 해 주세요") from None
    if not auth.verify_password(user.password_hash, body.current_password.get_secret_value()):
        auth.record_failure(db, user.email, ip)
        raise HTTPException(400, "현재 비밀번호가 맞지 않습니다")
    if body.new_password.get_secret_value() == body.current_password.get_secret_value():
        raise HTTPException(400, "지금과 다른 비밀번호를 써야 합니다")
    auth.clear_failures(db, user.email, ip)
    auth.change_password(db, user, body.new_password.get_secret_value())
    response.delete_cookie(COOKIE)
