"""질문을 읽고 어느 기능으로 보낼지 고른다.

순서:
    0. "해야 하나요", "며칠 안에"처럼 의무나 기한을 물으면 법령 검색이다
    1. 규칙: "사례", "판례"처럼 뜻이 분명한 낱말이 있으면 바로 정한다
    2. 임베딩: 예시 문장들의 평균 벡터와 가장 가까운 기능을 본다. 점검 기능은 "봐 줘",
       "진단해 줘"처럼 부탁하는 말이 있을 때만 고른다
    3. 나머지는 모두 법령 검색으로 보낸다. 임베딩이 다른 기능을 가리켰으면 화면에서 제안만 한다

왜 애매하면 법령 검색인가:
    잘못 보냈을 때의 손해가 다르다. 법령 질문을 점검 화면으로 보내면 답을 못 받지만,
    반대로 보내면 조문과 함께 "이 기능을 찾으셨나요?"가 나온다.

왜 "거절"을 고르지 않는가:
    라우터가 잘못 거절하면 답할 수 있는 질문도 막힌다. 거절로 보이는 질문은 법령 검색으로 보내고,
    조문을 읽은 LLM이 거절하게 한다 (rag/qa.py). 거절하는 곳을 한 군데로 모은 것이다.

LLM을 쓰지 않는 이유는 결정 020에 있다.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from compliance_assistant.rag.retrieval import TextEncoder

LAW, DECISION = "law_search", "decision_search"
POLICY, NOTICE, IMPACT = "policy_check", "ai_notice_check", "high_impact_check"
REFUSE = "refuse"
CHECKS = (POLICY, NOTICE, IMPACT)

# 의무나 기한을 묻는 말. "사건", "점검"이 들어 있어도 법을 묻는 질문이다
_DUTY = re.compile(
    r"야\s*(?:하|되|돼|할|될|합|됩)|며칠|언제까지|사건이?\s*(?:나면|생기|터지|발생하|일어나)"
)
# 봐 달라는 말. "확인하고 싶어요"처럼 물음이 아니라 부탁인 것만 잡는다
_REVIEW = re.compile(
    r"점검|검토|진단|검사|체크|평가해(?!야)|판정|빠진|누락|부족한"
    r"|(?:봐|살펴|확인해|돌려|표시해)\s*(?:줘|주|줄)|확인하고\s*싶"
)
_MINE = re.compile(r"우리|저희|제가|내가|첨부|붙여|붙였|올린|올릴|올렸|초안|만든|만들었|작성한|쓴")
_CASE = re.compile(
    r"사례|판례|판결|결정문|의결|사건|제재된|(?:처분|제재|과징금|과태료)(?:을|를)?\s*받은"
    r"|결정(?:이|은|을)?\s*(?:있|찾|요약|보여)"
)
_POLICY = re.compile(r"방침(?!\s*말고)")
_IMPACT = re.compile(r"고영향(?!\s*말고)")
_NOTICE = re.compile(
    r"(?:AI|인공지능|생성물|워터마크|챗봇).*(?:고지|표시|안내|문구|라벨)(?!\s*문?구?\s*말고)", re.I
)


@dataclass(frozen=True)
class Choice:
    tool: str
    suggest: str | None = None  # 법령 검색으로 보내면서 함께 제안할 기능


def by_rule(question: str) -> str | None:
    """뜻이 분명할 때만 고른다. 두 기능에 걸리면 정하지 않는다."""
    asks_review = bool(_REVIEW.search(question))
    found = set()
    if asks_review and _IMPACT.search(question):
        found.add(IMPACT)
    if asks_review and _POLICY.search(question):
        found.add(POLICY)
    if asks_review and _NOTICE.search(question):
        found.add(NOTICE)
    if _CASE.search(question) and not (asks_review and _MINE.search(question)):
        found.add(DECISION)
    return found.pop() if len(found) == 1 else None


class Router:
    def __init__(self, encoder: TextEncoder, examples: Iterable[tuple[str, str]]) -> None:
        """examples: (문장, 기능 이름). 켤 때 한 번 평균을 구해 둔다."""
        self.encoder = encoder
        pairs = list(examples)
        groups: dict[str, list[list[float]]] = defaultdict(list)
        vectors = encoder.encode_queries([text for text, _ in pairs])
        for (_, label), vector in zip(pairs, vectors, strict=True):
            groups[label].append(vector)
        self.centers = {
            label: _unit([sum(x) / len(vs) for x in zip(*vs, strict=True)])
            for label, vs in groups.items()
        }

    def rank(self, question: str) -> list[tuple[str, float]]:
        """가까운 기능부터 (이름, 유사도)."""
        v = _unit(self.encoder.encode_queries([question])[0])
        scores = {k: sum(a * b for a, b in zip(v, c, strict=True)) for k, c in self.centers.items()}
        return sorted(scores.items(), key=lambda item: (-item[1], item[0]))

    def choose(self, question: str) -> Choice:
        tool = by_rule(question)
        if _DUTY.search(question):
            return Choice(LAW, suggest=tool)
        if tool:
            return Choice(tool)
        nearest = self.rank(question)[0][0]
        if nearest in (LAW, REFUSE):
            return Choice(LAW)
        if nearest in CHECKS and _REVIEW.search(question):
            return Choice(nearest)
        return Choice(LAW, suggest=nearest)


def _unit(vector: Iterable[float]) -> list[float]:
    values = [float(x) for x in vector]
    size = math.hypot(*values)
    return [x / size for x in values]
