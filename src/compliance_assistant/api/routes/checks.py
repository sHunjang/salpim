"""문서 점검. 문서는 저장하지도 로그에 남기지도 않고, 결과와 근거 문장만 내 기록에 남긴다."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from compliance_assistant.api.deps import CurrentUser, Db
from compliance_assistant.checkers import ai_act
from compliance_assistant.checkers.policy import MISSING, NOTICE, check_policy
from compliance_assistant.db.models import Record
from compliance_assistant.security.pii import mask_pii

router = APIRouter(prefix="/checks", tags=["checks"])

EVIDENCE_MAX = 200


class Document(BaseModel):
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=30, max_length=100_000)
    ]


class CheckOut(BaseModel):
    record_id: uuid.UUID
    result: dict[str, Any]
    lines: list[str]  # 화면에 표시할 문서. 저장하지 않는다


@router.post("/privacy-policy")
def privacy_policy(body: Document, user: CurrentUser, db: Db) -> CheckOut:
    report = check_policy(body.text)
    items = []
    for item in report.items:
        # 근거 문장에는 담당자의 전화번호가 들어 있을 수 있어 가린 뒤에 저장한다
        evidence = None if item.line is None else mask_pii(report.lines[item.line]).text
        items.append(asdict(item) | {"evidence": evidence and evidence[:EVIDENCE_MAX]})
    missing = sum(i["status"] == MISSING for i in items)
    result = {"items": items, "missing": missing, "notice": NOTICE}
    title = f"처리방침 점검: 못 찾은 항목 {missing}개"
    record = Record(owner_id=user.id, kind="privacy_policy", title=title, body=result)
    db.add(record)
    db.commit()
    return CheckOut(record_id=record.id, result=result, lines=report.lines)


class AiAnswers(BaseModel):
    answers: dict[str, Literal["yes", "no", "unsure"]]
    areas: Annotated[list[str], Field(max_length=20)]


class AiCheckOut(BaseModel):
    record_id: uuid.UUID
    result: dict[str, Any]


@router.get("/ai/questions")
def ai_questions(_user: CurrentUser) -> dict[str, Any]:
    """화면과 판정이 같은 질문 목록을 쓰게 서버가 준다."""
    return ai_act.load_checklist()


@router.post("/ai")
def ai_check(body: AiAnswers, user: CurrentUser, db: Db) -> AiCheckOut:
    checklist = ai_act.load_checklist()
    area_names = {a["id"]: a["text"] for a in checklist["area"]} | {
        ai_act.NONE_OF_THEM: "해당하는 영역 없음",
        ai_act.UNSURE_AREA: "모름",
    }
    known = {q["id"] for q in checklist["question"]}
    # 모르는 이름을 조용히 넘기면 답이 빠진 채 판정하게 된다
    if not (body.answers.keys() <= known and set(body.areas) <= area_names.keys()):
        raise HTTPException(422, "없는 질문이나 영역입니다")
    if len(set(body.areas)) > 1 and {ai_act.NONE_OF_THEM, ai_act.UNSURE_AREA} & set(body.areas):
        raise HTTPException(422, "영역과 '없음'이나 '모름'은 함께 고를 수 없습니다")
    items = ai_act.check_ai(body.answers, body.areas)
    result = {
        "items": [asdict(i) for i in items],
        # 질문이 나중에 바뀌어도 그때 무엇에 답했는지 알 수 있게 글로 남긴다
        "answers": [
            {"question": q["text"], "answer": body.answers.get(q["id"], "unsure")}
            for q in checklist["question"]
        ],
        "areas": [area_names[a] for a in dict.fromkeys(body.areas)] or ["답하지 않음"],
        "basis": checklist["basis"],
        "notice": ai_act.NOTICE,
    }
    record = Record(owner_id=user.id, kind="ai_check", title="AI 자가진단", body=result)
    db.add(record)
    db.commit()
    return AiCheckOut(record_id=record.id, result=result)
