"""문서 점검. 문서는 저장하지도 로그에 남기지도 않고, 결과와 근거 문장만 내 기록에 남긴다."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, StringConstraints

from compliance_assistant.api.deps import CurrentUser, Db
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
