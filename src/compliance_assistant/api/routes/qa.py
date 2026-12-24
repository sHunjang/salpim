"""질문에 답하고, 내 기록에 남긴다."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from compliance_assistant.api.deps import CurrentUser, Db
from compliance_assistant.api.qa_worker import Busy, NotReady
from compliance_assistant.db.models import Record
from compliance_assistant.rag.qa import QaResult

router = APIRouter(prefix="/qa", tags=["qa"])


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


class Answer(BaseModel):
    record_id: uuid.UUID
    result: QaResult


@router.post("")
def ask(body: Question, request: Request, user: CurrentUser, db: Db) -> Answer:
    owner_id = user.id
    # 답을 쓰는 몇 초 동안 DB 연결을 붙잡지 않게 먼저 돌려준다
    db.rollback()
    worker = request.app.state.qa
    try:
        if worker is None:
            raise NotReady
        result = worker.ask(body.question)
    except NotReady:
        raise HTTPException(503, "질의응답 모델이 준비되지 않았습니다") from None
    except Busy:
        raise HTTPException(
            503, "질문이 많습니다. 잠시 뒤 다시 시도하세요", headers={"Retry-After": "10"}
        ) from None
    # 원래 질문은 저장하지 않는다. result에는 개인정보를 가린 질문만 들어 있다
    record = Record(owner_id=owner_id, kind="qa", title=result.question[:200], body=asdict(result))
    db.add(record)
    db.commit()
    return Answer(record_id=record.id, result=result)
