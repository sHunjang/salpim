"""로그인·가입의 보안 성질을 확인한다. 계정은 모두 지어낸 것이다."""

import logging
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from compliance_assistant.core.config import load_settings
from compliance_assistant.db.models import LoginFailure, LoginSession, User, utc_now
from compliance_assistant.security import auth

EMAIL, PASSWORD = "a@example.com", "correct horse battery"


def signup(client, email=EMAIL, password=PASSWORD, **extra):
    return client.post("/auth/signup", json={"email": email, "password": password, **extra})


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def test_signup_login_logout(client):
    assert signup(client).status_code == 201
    assert client.get("/auth/me").status_code == 401  # 가입만으로는 로그인되지 않는다
    assert login(client).status_code == 200
    assert client.get("/auth/me").json()["email"] == EMAIL
    client.post("/auth/logout")
    assert client.get("/auth/me").status_code == 401


def test_logout_kills_a_copied_cookie(client, new_client):
    signup(client)
    login(client)
    thief = new_client()
    thief.cookies.set("session", client.cookies["session"])
    assert thief.get("/auth/me").status_code == 200
    client.post("/auth/logout")
    assert thief.get("/auth/me").status_code == 401


def test_signup_cannot_choose_role(client, app):
    out = signup(client, role="admin", is_active=False, must_change_password=True).json()
    assert out == {"email": EMAIL, "role": "user", "must_change_password": False}
    with app.state.sessionmaker() as db:
        assert db.scalar(select(User.role)) == "user"


def test_database_stores_only_hashes(client, app):
    signup(client)
    login(client)
    with app.state.sessionmaker() as db:
        assert db.scalar(select(User.password_hash)).startswith("$argon2id$")
        assert db.scalar(select(LoginSession.token_hash)) != client.cookies["session"]


def test_cookie_flags(client):
    signup(client)
    cookie = login(client).headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie


def test_failure_does_not_reveal_whether_account_exists(client):
    signup(client)
    wrong, missing = login(client, password="wrong"), login(client, email="no@example.com")
    assert (wrong.status_code, wrong.json()) == (missing.status_code, missing.json())
    assert wrong.status_code == 401


def test_missing_account_still_checks_a_hash(client, monkeypatch):
    # 시간을 재는 테스트는 컴퓨터 상태에 따라 흔들리므로, 해시 확인을 하는지로 본다
    checked = []
    monkeypatch.setattr(auth, "verify_password", lambda h, _p: checked.append(h) or False)
    login(client, email="no@example.com")
    assert checked == [auth._DUMMY_HASH]


def test_too_many_failures_are_blocked_even_with_right_password(client):
    signup(client)
    for _ in range(auth.MAX_PER_ACCOUNT_AND_IP):
        assert login(client, password="wrong").status_code == 401
    assert login(client).status_code == 429


def test_limit_across_accounts_and_expiry(client, app, monkeypatch):
    monkeypatch.setattr(auth, "MAX_PER_IP", 3)
    signup(client)
    for n in range(3):
        login(client, email=f"x{n}@example.com")
    assert login(client).status_code == 429
    with app.state.sessionmaker() as db:
        db.execute(update(LoginFailure).values(at=utc_now() - auth.WINDOW - timedelta(seconds=1)))
        db.commit()
    assert login(client).status_code == 200


def test_password_change_ends_every_session(client, new_client):
    signup(client)
    other = new_client()
    login(client)
    login(other)
    body = {"current_password": PASSWORD, "new_password": "another long password"}
    assert client.post("/auth/password", json=body).status_code == 204
    assert client.get("/auth/me").status_code == other.get("/auth/me").status_code == 401
    assert login(client).status_code == 401
    assert login(client, password="another long password").status_code == 200


def test_password_change_needs_current_password(client):
    signup(client)
    login(client)
    body = {"current_password": "wrong", "new_password": "another long password"}
    assert client.post("/auth/password", json=body).status_code == 400


@pytest.mark.parametrize("change", [{"is_active": False}, None])
def test_disabled_account_or_expired_session_is_rejected(client, app, change):
    signup(client)
    login(client)
    with app.state.sessionmaker() as db:
        if change:
            db.execute(update(User).values(**change))
        else:
            db.execute(update(LoginSession).values(expires_at=utc_now() - timedelta(seconds=1)))
        db.commit()
    assert client.get("/auth/me").status_code == 401


def test_email_case_cannot_create_a_second_account(client):
    assert signup(client).status_code == 201
    assert signup(client, email="A@Example.com").status_code == 409


def test_other_site_cannot_post(client):
    headers = {"origin": "https://evil.example"}
    assert client.post("/auth/logout", headers=headers).status_code == 403
    assert client.post("/auth/logout", headers={"origin": "https://testserver"}).status_code == 204


def test_password_never_appears_in_errors_or_logs(client, caplog):
    caplog.set_level(logging.DEBUG)
    response = signup(client, password="short-pw")
    assert response.status_code == 422
    assert "short-pw" not in response.text and "short-pw" not in caplog.text


def test_settings_need_a_database_and_hide_it(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError):
        load_settings()
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:hidden@h/d")
    monkeypatch.setenv("COOKIE_SECURE", "flase")  # 오타면 안전한 쪽으로
    settings = load_settings()
    assert settings.cookie_secure and "hidden" not in repr(settings)
