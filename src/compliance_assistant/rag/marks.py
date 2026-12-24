"""조문을 줄 단위로 나누고, 답이 인용한 줄과 예외가 적힌 곳을 표시한다 (화면의 형광펜).

왜 코드로 하는지:
    법률 답변에서 흔한 실수는 "다만…"으로 시작하는 예외를 빠뜨리는 것이다. LLM에게 예외를
    찾게 하면 그것도 빠뜨릴 수 있으므로, 정해진 표현을 코드로 찾아 원문에 표시한다.

한계: 정해진 표현만 찾는다. "자신의 개인정보를 열람한 정보주체는"처럼 문장 속에 녹아 있는
      조건은 표시하지 못한다.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from compliance_assistant.rag.citations import CIRCLED, Citation

# "다만, …다."처럼 예외를 적은 문장 전체, 그리고 "…경우를 제외하고는" 같은 표현
_EXCEPTION = re.compile(r"다만,.*?다\.(?=\s|$)|다만,.*$|\S+(?:을|를|은|는)?\s?제외하고는")
_ITEM = re.compile(r"(\d+)(?:의(\d+))?\.\s")


@dataclass(frozen=True)
class Line:
    text: str
    paragraph: int | None  # 몇 번째 항인지. 항이 없는 조문이면 None
    cited: bool = False
    exceptions: list[tuple[int, int]] = field(default_factory=list)  # 글 안의 시작과 끝 자리


def mark_lines(text: str, citations: Sequence[Citation]) -> list[Line]:
    """조문 하나를 줄로 나눈다. citations는 이 조문을 가리키는, 확인된 인용만 받는다."""
    lines: list[Line] = []
    paragraph: int | None = None
    item: int | None = None
    for number, raw in enumerate(text.splitlines()):
        line = raw.strip()
        if not line:
            continue
        starts_item = _ITEM.match(line)
        if line[0] in CIRCLED:
            paragraph, item = CIRCLED.index(line[0]) + 1, None
        elif starts_item:
            # "3의2."는 제3호의2로 제3호와 다르다. 인용은 이를 구분하지 못하므로 번호를 비운다
            item = None if starts_item[2] else int(starts_item[1])
        is_head = item is None and not starts_item
        cited = number > 0 and any(
            c.paragraph in (None, paragraph)
            and (c.item == item if c.item is not None and not is_head else True)
            # "제2조"처럼 조만 적은 인용은 어느 항인지 모르므로, 항이 있는 조문에는 긋지 않는다
            and not (c.paragraph is None and c.item is None and paragraph is not None)
            for c in citations
        )
        spans = [m.span() for m in _EXCEPTION.finditer(line)]
        lines.append(Line(line, paragraph, cited, spans))
    return lines
