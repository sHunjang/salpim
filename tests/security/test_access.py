"""권한 검사: 남의 기록, 관리자 기능, 슈퍼유저, 감사 로그. 계정은 모두 지어낸 것이다."""

import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select, update

from compliance_assistant import cli
from compliance_assistant.db.models import AuditLog, Record, User
from compliance_assistant.security import auth
from compliance_assistant.security.admin import AdminError, create_superuser, update_user

PASSWORD, ADMIN_PASSWORD = "correct horse battery", "temporary admin pass"
ROOT = "root@example.com"
# 로그인하지 않아도 되는 주소. 여기에 없는데 열려 있으면 테스트가 실패한다
PUBLIC = {("post", "/auth/signup"), ("post", "/auth/login"), ("post", "/auth/logout")}


def sign_in(browser, email, password=PASSWORD):
    return browser.post("/auth/login", json={"email": email, "password": password})


@pytest.fixture
def member(new_client):
    """가입하고 로그인한 일반 사용자를 만드는 함수."""

    def make(email):
        browser = new_client()
        browser.post("/auth/signup", json={"email": email, "password": PASSWORD})
        assert sign_in(browser, email).status_code == 200
        return browser

    return make


@pytest.fixture
def admin(new_client, app):
    """첫 비밀번호까지 바꾼 관리자."""
    with app.state.sessionmaker() as db:
        create_superuser(db, ROOT, ADMIN_PASSWORD)
    browser = new_client()
    sign_in(browser, ROOT, ADMIN_PASSWORD)
    body = {"current_password": ADMIN_PASSWORD, "new_password": PASSWORD}
    assert browser.post("/auth/password", json=body).status_code == 204
    assert sign_in(browser, ROOT).status_code == 200
    return browser


def user_id(app, email):
    with app.state.sessionmaker() as db:
        return db.scalar(select(User.id).where(User.email == email))


def add_record(app, email):
    with app.state.sessionmaker() as db:
        owner = db.scalar(select(User.id).where(User.email == email))
        record = Record(owner_id=owner, kind="qa", title="제목", body={"answer": "비밀 답변"})
        db.add(record)
        db.commit()
        return record.id


def all_routes(app):
    """앱의 모든 주소. 번호 자리는 무작위 값으로 채운다."""
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            yield method, path, re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)


def test_every_route_needs_login_unless_listed(client, app):
    seen = set()
    for method, path, url in all_routes(app):
        seen.add((method, path))
        if (method, path) not in PUBLIC:
            assert client.request(method, url, json={}).status_code == 401, (method, path)
    assert seen >= PUBLIC and len(seen) > len(PUBLIC)


def test_normal_user_cannot_use_any_admin_route(member, app):
    browser = member("a@example.com")
    urls = [(m, u) for m, p, u in all_routes(app) if p.startswith("/admin")]
    assert urls
    for method, url in urls:
        assert browser.request(method, url, json={}).status_code == 403, (method, url)


def test_api_documentation_is_not_public(client):
    assert {client.get(p).status_code for p in ("/docs", "/redoc", "/openapi.json")} == {404}


def test_other_peoples_records_look_missing(member, app):
    alice, bob = member("alice@example.com"), member("bob@example.com")
    record = add_record(app, "alice@example.com")
    missing = bob.get(f"/records/{uuid.uuid4()}")
    stolen = bob.get(f"/records/{record}")
    assert (stolen.status_code, stolen.json()) == (missing.status_code, missing.json())
    assert stolen.status_code == 404
    assert bob.delete(f"/records/{record}").status_code == 404
    assert bob.get("/records").json() == []
    # 주인은 볼 수 있고, bob의 지우기 요청은 효과가 없었다
    assert alice.get(f"/records/{record}").json()["body"] == {"answer": "비밀 답변"}
    assert alice.delete(f"/records/{record}").status_code == 204
    assert alice.get(f"/records/{record}").status_code == 404


def test_admin_cannot_read_records_either(member, admin, app):
    member("alice@example.com")
    record = add_record(app, "alice@example.com")
    assert admin.get(f"/records/{record}").status_code == 404


def test_superuser_must_change_password_first(new_client, app):
    with app.state.sessionmaker() as db:
        create_superuser(db, ROOT, ADMIN_PASSWORD)
    browser = new_client()
    assert sign_in(browser, ROOT, ADMIN_PASSWORD).json()["must_change_password"] is True
    assert browser.get("/admin/users").status_code == 403
    assert browser.get("/records").status_code == 403


def test_superuser_only_once_even_at_the_same_time(app):
    def attempt(n):
        with app.state.sessionmaker() as db:
            try:
                return bool(create_superuser(db, f"root{n}@example.com", ADMIN_PASSWORD))
            except AdminError:
                return False

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(attempt, range(4))) == 1


def test_superuser_cannot_take_over_an_existing_account(member, app):
    member(ROOT)
    with app.state.sessionmaker() as db, pytest.raises(AdminError):
        create_superuser(db, ROOT, ADMIN_PASSWORD)


def test_role_change_and_disable_take_effect_at_once(member, admin, app):
    browser = member("a@example.com")
    url = f"/admin/users/{user_id(app, 'a@example.com')}"
    assert admin.patch(url, json={"role": "admin"}).json()["role"] == "admin"
    assert browser.get("/auth/me").status_code == 401  # 다시 로그인해야 한다
    sign_in(browser, "a@example.com")
    assert browser.get("/admin/users").status_code == 200
    admin.patch(url, json={"role": "user"})
    sign_in(browser, "a@example.com")
    assert browser.get("/admin/users").status_code == 403
    admin.patch(url, json={"is_active": False})
    assert browser.get("/auth/me").status_code == 401
    assert sign_in(browser, "a@example.com").status_code == 401


def test_admin_cannot_change_self_or_unknown_fields(admin, app):
    me = f"/admin/users/{user_id(app, ROOT)}"
    assert admin.patch(me, json={"role": "user"}).status_code == 409
    assert admin.patch(me, json={"password_hash": "x"}).status_code == 422
    assert admin.patch(f"/admin/users/{uuid.uuid4()}", json={}).status_code == 404


def test_two_admins_cannot_remove_each_other(member, admin, app):
    """내 권한이 빠지는 중에 내가 보낸 요청은, 그 일이 끝나길 기다렸다가 거부돼야 한다."""
    member("b@example.com")
    me, other = user_id(app, ROOT), user_id(app, "b@example.com")
    admin.patch(f"/admin/users/{other}", json={"role": "admin"})

    def demote_other():
        with app.state.sessionmaker() as db:
            return update_user(db, db.get(User, me), other, role="user")

    with ThreadPoolExecutor(1) as pool, app.state.sessionmaker() as db:
        db.execute(update(User).where(User.id == me).values(role="user"))  # 아직 commit 전
        waiting = pool.submit(demote_other)
        with pytest.raises(TimeoutError):  # 잠금이 없으면 기다리지 않고 바로 끝난다
            waiting.result(timeout=0.7)
        db.commit()
        with pytest.raises(AdminError):
            waiting.result(timeout=5)
    with app.state.sessionmaker() as db:
        assert db.scalar(select(User.id).where(User.role == "admin")) == other


def test_audit_log_has_the_change_but_no_personal_data(member, admin, app):
    member("a@example.com")
    target = user_id(app, "a@example.com")
    admin.patch(f"/admin/users/{target}", json={"role": "admin"})
    admin.patch(f"/admin/users/{target}", json={"role": "admin"})  # 바뀐 것이 없으면 적지 않는다
    rows = admin.get("/admin/audit").json()
    assert [r["action"] for r in rows] == ["user.update", "superuser.create"]
    assert rows[0]["detail"] == {"role": ["user", "admin"]}
    assert (rows[0]["actor_id"], rows[0]["target_id"]) == (str(user_id(app, ROOT)), str(target))
    text = json.dumps(rows)
    assert "@" not in text and "argon2" not in text and PASSWORD not in text


def test_user_list_hides_password_hash(admin):
    assert "argon2" not in admin.get("/admin/users").text


def test_password_change_attempts_are_limited(member):
    browser = member("a@example.com")
    body = {"current_password": "wrong", "new_password": "another long password"}
    for _ in range(auth.MAX_PER_ACCOUNT_AND_IP):
        assert browser.post("/auth/password", json=body).status_code == 400
    body["current_password"] = PASSWORD
    assert browser.post("/auth/password", json=body).status_code == 429


def test_cli_creates_superuser_without_printing_password(app, database_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setattr("builtins.input", lambda _prompt: ROOT)
    monkeypatch.setattr("getpass.getpass", lambda _prompt: ADMIN_PASSWORD)
    cli.main(["create-superuser"])
    assert ADMIN_PASSWORD not in capsys.readouterr().out
    with pytest.raises(SystemExit, match="이미 있습니다"):
        cli.main(["create-superuser"])
    with app.state.sessionmaker() as db:
        assert db.scalar(select(func.count()).select_from(AuditLog)) == 1


def test_successful_password_change_forgets_earlier_typos(member):
    browser = member("a@example.com")
    body = {"current_password": "wrong", "new_password": "another long password"}
    for _ in range(auth.MAX_PER_ACCOUNT_AND_IP - 1):
        browser.post("/auth/password", json=body)
    body["current_password"] = PASSWORD
    assert browser.post("/auth/password", json=body).status_code == 204
    assert sign_in(browser, "a@example.com", "typo").status_code == 401
    assert sign_in(browser, "a@example.com", "another long password").status_code == 200
