"""내 기록(질의응답, 문서 점검 결과) 보기와 지우기. 기록을 만드는 것은 각 기능이 한다.

남의 기록을 막는 방법:
    번호로 찾은 뒤 주인을 확인하지 않고, 처음부터 "번호 + 내 것"으로 찾는다. 확인을 빠뜨릴 수 없다.
    남의 것이면 403이 아니라 404를 준다. 403은 "그 번호의 기록이 있다"는 것을 알려 주기 때문이다.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, select

from compliance_assistant.api.deps import CurrentUser, Db
from compliance_assistant.db.models import Record

router = APIRouter(prefix="/records", tags=["records"])


class RecordItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    title: str
    created_at: datetime


class RecordOut(RecordItem):
    body: dict[str, Any]


@router.get("")
def list_records(
    user: CurrentUser, db: Db, limit: Annotated[int, Query(ge=1, le=100)] = 50
) -> list[RecordItem]:
    mine = select(Record).where(Record.owner_id == user.id)
    rows = db.scalars(mine.order_by(Record.created_at.desc()).limit(limit))
    return [RecordItem.model_validate(r) for r in rows]


@router.get("/{record_id}")
def get_record(record_id: uuid.UUID, user: CurrentUser, db: Db) -> RecordOut:
    record = db.scalar(select(Record).where(Record.id == record_id, Record.owner_id == user.id))
    if record is None:
        raise HTTPException(404, "기록을 찾을 수 없습니다")
    return RecordOut.model_validate(record)


@router.delete("/{record_id}", status_code=204)
def delete_record(record_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    found = db.scalar(
        delete(Record)
        .where(Record.id == record_id, Record.owner_id == user.id)
        .returning(Record.id)
    )
    db.commit()
    if found is None:
        raise HTTPException(404, "기록을 찾을 수 없습니다")
