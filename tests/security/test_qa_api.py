"""질의응답 주소: 저장되는 내용과 오류 응답. 모델은 가짜다."""

import pytest
from sqlalchemy import select

from compliance_assistant.api.qa_worker import Busy
from compliance_assistant.db.models import Record
from compliance_assistant.rag.qa import QaResult
from compliance_assistant.routing.assistant import Decision, DecisionResult, Reply
from compliance_assistant.security.pii import mask_pii

ACCOUNT = {"email": "asker@example.com", "password": "correct horse battery"}


class FakeWorker:
    def ask(self, question, tool=None):
        masked = mask_pii(question)
        if tool == "decision_search":
            found = [Decision("2025-01-02", "사실", "○○는 유출하였다")]
            return Reply(tool, DecisionResult(masked.text, found, masked=masked.counts))
        if "점검" in question:
            return Reply("policy_check")
        result = QaResult(masked.text, "answered", "답", masked=masked.counts)
        return Reply("law_search", result, suggest="policy_check")


@pytest.fixture
def browser(client):
    client.post("/auth/signup", json=ACCOUNT)
    assert client.post("/auth/login", json=ACCOUNT).status_code == 200
    return client


def test_only_the_masked_question_is_stored(browser, app):
    app.state.qa = FakeWorker()
    response = browser.post("/qa", json={"question": "010-1234-5678 지워도 되나요?"})
    assert response.status_code == 200
    assert response.json()["result"]["notice"]
    with app.state.sessionmaker() as db:
        record = db.scalar(select(Record))
    assert record.title == "[전화번호] 지워도 되나요?"
    assert "1234" not in str(record.body)
    saved = browser.get(f"/records/{response.json()['record_id']}")
    assert saved.json()["body"]["answer"] == "답"


def test_not_ready_and_busy(browser, app):
    assert browser.post("/qa", json={"question": "질문입니다"}).status_code == 503

    class Full:
        def ask(self, question, tool=None):
            raise Busy

    app.state.qa = Full()
    response = browser.post("/qa", json={"question": "질문입니다"})
    assert (response.status_code, response.headers["retry-after"]) == (503, "10")


@pytest.mark.parametrize("question", ["", "  ", "가" * 501, None])
def test_bad_questions_are_rejected(browser, app, question):
    app.state.qa = FakeWorker()
    assert browser.post("/qa", json={"question": question}).status_code == 422


def test_guide_leaves_no_record_and_decisions_do(browser, app):
    app.state.qa = FakeWorker()
    guide = browser.post("/qa", json={"question": "우리 방침 점검해 줘"}).json()
    assert (guide["tool"], guide["record_id"], guide["result"]) == ("policy_check", None, None)
    assert browser.get("/records").json() == []

    body = {"question": "010-1234-5678 유출 사례", "tool": "decision_search"}
    reply = browser.post("/qa", json=body).json()
    saved = browser.get(f"/records/{reply['record_id']}").json()
    assert saved["kind"] == "decision"
    assert saved["body"]["decisions"] == reply["result"]["decisions"]
    assert "1234" not in str(saved)


def test_only_known_tools_can_be_picked(browser, app):
    app.state.qa = FakeWorker()
    for tool in ("policy_check", "admin", ""):
        assert browser.post("/qa", json={"question": "질문", "tool": tool}).status_code == 422
