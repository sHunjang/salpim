"""질문을 맞는 기능으로 보내고, 답이 나오면 내 기록에 남긴다."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from compliance_assistant.api.deps import CurrentUser, Db
from compliance_assistant.api.qa_worker import Busy, NotReady
from compliance_assistant.db.models import Record
from compliance_assistant.rag.qa import QaResult
from compliance_assistant.routing.assistant import DecisionResult
from compliance_assistant.routing.router import DECISION

router = APIRouter(prefix="/qa", tags=["qa"])


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]
    # 비우면 질문을 읽고 고른다. 사용자가 다른 기능으로 바꿀 때만 채운다
    tool: Literal["law_search", "decision_search"] | None = None


class Answer(BaseModel):
    tool: str
    record_id: uuid.UUID | None = None  # 점검 화면을 안내할 때는 남길 답이 없다
    result: QaResult | DecisionResult | None = None
    suggest: str | None = None


@router.post("")
def ask(body: Question, request: Request, user: CurrentUser, db: Db) -> Answer:
    owner_id = user.id
    # 답을 쓰는 몇 초 동안 DB 연결을 붙잡지 않게 먼저 돌려준다
    db.rollback()
    worker = request.app.state.qa
    try:
        if worker is None:
            raise NotReady
        reply = worker.ask(body.question, body.tool)
    except NotReady:
        raise HTTPException(503, "질의응답 모델이 준비되지 않았습니다") from None
    except Busy:
        raise HTTPException(
            503, "질문이 많습니다. 잠시 뒤 다시 시도하세요", headers={"Retry-After": "10"}
        ) from None
    result = reply.result
    if result is None:
        return Answer(tool=reply.tool)
    if isinstance(result, DecisionResult) and not result.available:
        return Answer(tool=reply.tool, result=result)  # 찾아보지 못했으니 기록도 남기지 않는다
    # 원래 질문은 저장하지 않는다. result에는 개인정보를 가린 질문만 들어 있다
    record = Record(
        owner_id=owner_id,
        kind="decision" if reply.tool == DECISION else "qa",
        title=result.question[:200],
        body=asdict(result),
    )
    db.add(record)
    db.commit()
    return Answer(tool=reply.tool, record_id=record.id, result=result, suggest=reply.suggest)
