"""질의응답 주소: 저장되는 내용과 오류 응답. 모델은 가짜다."""

import pytest
from sqlalchemy import select

from compliance_assistant.api.qa_worker import Busy
from compliance_assistant.db.models import Record
from compliance_assistant.rag.qa import QaResult
from compliance_assistant.security.pii import mask_pii

ACCOUNT = {"email": "asker@example.com", "password": "correct horse battery"}


class FakeWorker:
    def ask(self, question):
        masked = mask_pii(question)
        return QaResult(masked.text, "answered", "답", masked=masked.counts)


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
        def ask(self, question):
            raise Busy

    app.state.qa = Full()
    response = browser.post("/qa", json={"question": "질문입니다"})
    assert (response.status_code, response.headers["retry-after"]) == (503, "10")


@pytest.mark.parametrize("question", ["", "  ", "가" * 501, None])
def test_bad_questions_are_rejected(browser, app, question):
    app.state.qa = FakeWorker()
    assert browser.post("/qa", json={"question": question}).status_code == 422
