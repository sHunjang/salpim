"""질문을 맞는 기능으로 보내고, 그 결과를 한 가지 모양으로 돌려준다.

- 법령 검색: 조문을 찾아 LLM이 답한다 (rag/qa.py)
- 결정례 검색: 비슷한 사건의 글을 찾아 그대로 보여 준다. LLM은 쓰지 않는다.
  결정문을 요약하다 처분이나 금액을 틀리면, 있지도 않은 처분을 만들어 내는 셈이기 때문이다
- 점검: 문서나 답변이 더 필요하므로 어느 화면으로 가면 되는지만 알려 준다
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

from compliance_assistant.rag.decision_search import (
    build_decision_index,
    load_vectors,
    search_decisions,
    vector_key,
)
from compliance_assistant.rag.qa import QaResult, QaService, load_service
from compliance_assistant.rag.retrieval import (
    DEFAULT_MODEL,
    EMBEDDING_MODELS,
    load_chunk_rows,
    open_client,
)
from compliance_assistant.routing.router import CHECKS, DECISION, LAW, Choice, Router
from compliance_assistant.security.pii import mask_pii
from compliance_assistant.training.dataset import parse_source

log = logging.getLogger(__name__)
EXAMPLES = Path("training/synth/tool_choice.txt")
DECISION_CHUNKS = Path("data/processed/decision_chunks.jsonl")
DECISION_VECTORS = Path("data/processed/decision_vectors.npz")
TOP_DECISIONS = 5
DECISION_NOTICE = (
    "질문과 비슷한 순서로 찾은 결정문의 일부입니다. 이름은 ○○로 가렸습니다. "
    "사건마다 사정이 달라 같은 결과가 나온다는 뜻은 아닙니다."
)


@dataclass(frozen=True)
class Decision:
    """화면에 보여 줄 결정문. 처분받은 곳을 찾아낼 수 있는 결정문 번호는 넣지 않는다."""

    decided_on: str | None
    kind: str  # 주문, 사실, 판단, 처분
    text: str


@dataclass(frozen=True)
class DecisionResult:
    question: str  # 개인정보를 가린 질문
    decisions: list[Decision]
    available: bool = True  # 이 서버에 결정문이 있는지
    masked: dict[str, int] = field(default_factory=dict)
    notice: str = DECISION_NOTICE


@dataclass(frozen=True)
class Reply:
    tool: str
    result: QaResult | DecisionResult | None = None  # 점검이면 없다
    suggest: str | None = None


class Assistant:
    def __init__(self, qa: QaService, router: Router, decisions: Any | None = None) -> None:
        self.qa, self.router, self.decisions = qa, router, decisions

    def ask(self, question: str, tool: str | None = None) -> Reply:
        """tool을 주면 고르지 않고 그 기능을 쓴다. 잘못 골랐을 때 사용자가 바꾸는 길이다."""
        choice = Choice(tool) if tool else self.router.choose(mask_pii(question).text)
        if choice.tool in CHECKS:
            return Reply(choice.tool)
        if choice.tool == DECISION:
            return Reply(DECISION, self.find_decisions(question))
        return Reply(LAW, self.qa.ask(question), choice.suggest)

    def find_decisions(self, question: str) -> DecisionResult:
        masked = mask_pii(question)
        if self.decisions is None:
            return DecisionResult(masked.text, [], available=False, masked=masked.counts)
        hits = search_decisions(self.decisions, self.qa.encoder, masked.text, TOP_DECISIONS)
        found = [Decision(h.decided_on, h.kind, h.text) for h in hits]
        return DecisionResult(masked.text, found, masked=masked.counts)


def load_assistant() -> Assistant:
    """실제 모델로 만든다. 결정문이 없으면 결정례 검색만 빼고 켠다."""
    qa = load_service()
    examples = parse_source(EXAMPLES.read_text(encoding="utf-8"), "tool")
    router = Router(qa.encoder, [(e.text, e.label) for e in examples])
    decisions = None
    if DECISION_CHUNKS.exists() and DECISION_VECTORS.exists():
        rows = load_chunk_rows(DECISION_CHUNKS)
        try:
            vectors = load_vectors(
                DECISION_VECTORS, vector_key(rows, EMBEDDING_MODELS[DEFAULT_MODEL])
            )
            decisions = build_decision_index(open_client(), rows, qa.encoder, vectors)
        except (ValueError, KeyError, EOFError, OSError, BadZipFile) as error:
            # 옛 벡터이거나 저장하다 끊긴 파일이다. 법령 질의응답까지 멈추지 않게 결정례만 끈다
            log.warning("결정례 검색을 끕니다: %s", error)
    else:
        log.warning("결정문 파일이 없어 결정례 검색 없이 켭니다")
    return Assistant(qa, router, decisions)
