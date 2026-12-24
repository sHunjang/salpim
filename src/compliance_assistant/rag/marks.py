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
_TITLE = re.compile(r"^\s*제\d+조(?:의\d+)?\([^)]*\)")
_ITEM = re.compile(r"(\d+)(?:의(\d+))?\.\s")


@dataclass(frozen=True)
class Line:
    text: str
    paragraph: int | None  # 몇 번째 항인지. 항이 없는 조문이면 None
    cited: bool = False
    exceptions: list[tuple[int, int]] = field(default_factory=list)  # 글 안의 시작과 끝 자리


def mark_lines(text: str, citations: Sequence[Citation]) -> list[Line]:
    """조문 하나를 줄로 나눈다. citations는 이 조문을 가리키는, 확인된 인용만 받는다.

    제목("제29조(안전조치의무)")은 뺀다. 항이 없는 조문은 같은 줄에 본문이 이어지므로
    줄을 통째로 버리면 안 된다.
    """
    # 먼저 줄마다 (글, 항, 호)를 정한다. 호는 (3, 2) = 제3호의2, 호에 속하지 않으면 None
    parsed: list[tuple[str, int | None, tuple[int, int] | None]] = []
    paragraph: int | None = None
    item: tuple[int, int] | None = None
    title = m[0].strip() if (m := _TITLE.match(text)) else None
    for raw in text.splitlines():
        line = raw.strip()
        if title:  # 긴 조문은 조각마다 같은 제목이 되풀이되므로 첫 줄이 아니어도 뺀다
            line = line.removeprefix(title).strip()
        if not line:
            continue
        if line[0] in CIRCLED:
            paragraph, item = CIRCLED.index(line[0]) + 1, None
        elif m := _ITEM.match(line):
            item = (int(m[1]), int(m[2] or 0))
        parsed.append((line, paragraph, item))

    # 항마다 어떤 호가 있는지. "제18조 제7호"처럼 항을 뺀 인용이 어느 항인지 찾을 때 쓴다
    places = {(p, i) for _, p, i in parsed}

    def is_cited(c: Citation, paragraph: int | None, item: tuple[int, int] | None) -> bool:
        if c.paragraph is None and c.item is None:
            # "제2조"처럼 조만 적으면 어느 항인지 모르므로, 항이 있는 조문에는 긋지 않는다
            return paragraph is None
        if c.paragraph not in (None, paragraph):
            return False
        if c.item is None:
            return True
        # 인용한 호와, 그 호를 거느린 항의 첫 문장. 제3호의2는 제3호와 다르므로 긋지 않는다
        wanted = (c.item, 0)
        return item == wanted or (item is None and (paragraph, wanted) in places)

    return [
        Line(
            line,
            paragraph,
            any(is_cited(c, paragraph, item) for c in citations),
            [m.span() for m in _EXCEPTION.finditer(line)],
        )
        for line, paragraph, item in parsed
    ]
