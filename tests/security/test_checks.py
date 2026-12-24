import logging

import pytest

from compliance_assistant.api.app import MAX_BODY

DOC = "1. 처리 목적\n회원 관리\n개인정보 보호책임자\n홍길동 010-1234-5678\n비밀스러운 문장입니다."


@pytest.fixture
def user(app):
    from fastapi.testclient import TestClient

    client = TestClient(app, base_url="https://testserver")
    account = {"email": "check@example.com", "password": "correct horse battery"}
    assert client.post("/auth/signup", json=account).status_code == 201
    assert client.post("/auth/login", json=account).status_code == 200
    return client


def test_login_required(app):
    from fastapi.testclient import TestClient

    assert TestClient(app).post("/checks/privacy-policy", json={"text": DOC}).status_code == 401


def test_only_result_and_masked_evidence_are_saved(user, caplog):
    with caplog.at_level(logging.DEBUG):
        response = user.post("/checks/privacy-policy", json={"text": DOC})
    assert response.status_code == 200
    saved = user.get(f"/records/{response.json()['record_id']}").text
    assert "[전화번호]" in saved and "1234-5678" not in saved
    assert "비밀스러운" not in saved
    assert "비밀스러운" not in caplog.text


def test_size_limits(user):
    assert user.post("/checks/privacy-policy", json={"text": "가" * 100_001}).status_code == 422
    assert user.post("/checks/privacy-policy", content=b"x" * (MAX_BODY + 1)).status_code == 413
    # 길이를 알리지 않고 조금씩 보내는 요청
    assert user.post("/checks/privacy-policy", content=iter([b"{}"])).status_code == 411


def test_ai_check_is_saved_and_rejects_unknown_input(user):
    body = {"answers": {"provider": "yes", "generative": "yes"}, "areas": ["none"]}
    response = user.post("/checks/ai", json=body)
    assert response.status_code == 200
    saved = user.get(f"/records/{response.json()['record_id']}").json()
    assert saved["kind"] == "ai_check" and saved["body"] == response.json()["result"]
    for wrong in (
        {"answers": {"nope": "yes"}, "areas": []},
        {"answers": {"provider": "maybe"}, "areas": []},
        {"answers": {}, "areas": ["nope"]},
        {"answers": {}, "areas": ["none", "health"]},
    ):
        assert user.post("/checks/ai", json=wrong).status_code == 422
