"""이름을 가린 결정문을 "사실 / 판단 / 처분" 같은 단락으로 나눈다.

한 줄 요약:
    결정문은 Ⅰ, Ⅱ, Ⅲ 제목 순서가 거의 같다. 그 제목에서 먼저 자르고, 길면 문장 끝에서 더 자른다.

왜 제목에서 자르는가:
    "무슨 일이 있었나"와 "왜 위반인가"는 찾는 질문이 다르다. 글자 수로만 자르면 둘이 섞인다.

입력은 반드시 mask_decision이 "써도 된다"고 한 결과여야 한다. 아니면 오류를 낸다.
이름이 남은 글이 실수로 색인되는 일을 코드로 막기 위해서다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from compliance_assistant.ingest.decision_mask import Masked

MAX_CHARS = 1200  # 법령 청크와 같은 값
_HEADING = re.compile(r"(?=[ⅠⅡⅢⅣⅤⅥⅦⅧ]\.\s*[가-힣])")
# 문장 끝("다.") 또는 다음 항목("가. ", "1) ") 앞에서 자를 수 있다
_BREAK = re.compile(r"(?<=다\.)|(?=\s[가-하]\.\s)|(?=\s\d\)\s)")
_KINDS = (
    ("사실", re.compile(r"기초\s*사실|일반\s*현황|조사\s*(?:결과|개요)|사실조사")),
    ("판단", re.compile(r"위법성|판단")),
    ("처분", re.compile(r"처분|시정조치|개선권고|결론|과징금|과태료")),
)


@dataclass(frozen=True)
class DecisionChunk:
    """결정문 조각 하나. 기업명과 신청인은 어떤 칸에도 없다."""

    chunk_id: str  # "ppc:10471:3"
    decision_id: str
    decided_on: str | None  # "2026-04-08". 의결일이 빈 건은 None
    kind: str  # 주문 / 사실 / 판단 / 처분 / 기타
    text: str


def _kind(text: str) -> str:
    """제목 부분(앞 25자)을 보고 단락의 종류를 정한다."""
    head = text[:25]
    return next((name for name, pattern in _KINDS if pattern.search(head)), "기타")


def split_long(text: str, max_chars: int) -> list[str]:
    """max_chars를 넘지 않게 문장 단위로 모은다. 한 문장이 너무 길 때만 글자 수로 자른다."""
    pieces: list[str] = []
    current = ""
    for part in _BREAK.split(text):
        if current and len(current) + len(part) > max_chars:
            pieces.append(current)
            current = ""
        current += part
        while len(current) > max_chars:
            pieces.append(current[:max_chars])
            current = current[max_chars:]
    pieces.append(current)
    return [p.strip() for p in pieces if p.strip()]


def build_decision_chunks(
    decision_id: str, masked: Masked, decided_on: date | None, max_chars: int = MAX_CHARS
) -> list[DecisionChunk]:
    """결정문 한 건을 조각으로 나눈다. 결정요지는 안건번호와 날짜뿐이라 넣지 않는다."""
    if not masked.usable:
        raise ValueError(f"이름이 남았을 수 있는 결정문입니다: {decision_id}")
    day = decided_on.isoformat() if decided_on else None
    parts = [("주문", masked.sections.get("주문", ""))]
    parts += [(_kind(p), p) for p in _HEADING.split(masked.sections.get("이유", ""))]
    texts = [
        (kind, piece)
        for kind, part in parts
        for piece in split_long(" ".join(part.split()), max_chars)
    ]
    return [
        DecisionChunk(f"ppc:{decision_id}:{n}", decision_id, day, kind, piece)
        for n, (kind, piece) in enumerate(texts, start=1)
    ]
