"""벡터 검색으로 넉넉히 찾은 조문을 리랭커로 다시 줄 세운다.

한 줄 요약:
    후보 조문 20개를 질문과 나란히 읽고 점수를 매겨, 더 잘 맞는 조문을 위로 올린다.

처리 순서:
    1) 벡터 검색이 후보 조문을 고른다 (retrieval.search)
    2) 후보 조문의 모든 조각을 (질문, 조각) 짝으로 만들어 리랭커가 점수를 매긴다
    3) 조문마다 가장 높은 조각 점수를 쓰고, 점수 순서로 다시 세운다

왜 두 단계인가:
    임베딩은 질문과 조문을 따로 읽어 빠르지만 거칠다. 리랭커는 둘을 함께 읽어 정확하지만 느리다.
    그래서 빠른 쪽으로 후보를 줄이고, 느린 쪽은 후보에만 쓴다.
    후보에 없는 조문은 리랭커가 되살릴 수 없다.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from compliance_assistant.rag.evalset import ArticleKey
from compliance_assistant.rag.retrieval import SearchHit, document_text


@dataclass(frozen=True)
class RerankerSpec:
    """리랭커 하나의 설정. revision으로 버전을 고정해야 나중에 같은 점수가 나온다."""

    model_id: str
    revision: str


# 모두 Apache 2.0이고, 내려받은 저장소의 코드를 실행하지 않아도(trust_remote_code 없이) 돌아간다
RERANKERS = {
    "bge-v2-m3": RerankerSpec(
        "BAAI/bge-reranker-v2-m3", "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
    ),
    "bge-v2-m3-ko": RerankerSpec(
        "dragonkue/bge-reranker-v2-m3-ko", "2aca5884ecac490192af9ebd86836d9073d826cd"
    ),
    "gte-base": RerankerSpec(
        "Alibaba-NLP/gte-multilingual-reranker-base", "9ba3cad4568fc0c9299265c963d1eb11df23840d"
    ),
    "qwen3-0.6b": RerankerSpec(
        "Qwen/Qwen3-Reranker-0.6B", "e61197ed45024b0ed8a2d74b80b4d909f1255473"
    ),
}
# 리랭커를 쓸 때의 기본값. 법령 검색에서는 기본으로 쓰지 않는다: 처음 보는 문항에서 점수가
# 낮아졌다 (docs/tech-decisions.md 012). 이 모델을 고른 이유는 009에 있다
DEFAULT_RERANKER = "qwen3-0.6b"
CANDIDATES = 20  # 벡터 검색에서 넘겨받을 조문 수


class PairScorer(Protocol):
    """질문과 글들을 받아 글마다 점수를 주면 무엇이든 된다. 테스트에서는 가짜를 넣는다."""

    def score(self, question: str, texts: Sequence[str]) -> list[float]: ...


class Reranker:
    """sentence-transformers의 CrossEncoder로 실제 모델을 돌린다."""

    def __init__(self, spec: RerankerSpec, *, device: str | None = None) -> None:
        # 불러오는 데 몇 초 걸리므로, 실제로 쓸 때만 가져온다
        from sentence_transformers import CrossEncoder

        self.spec = spec
        # float16: 숫자를 절반 크기로 저장해 메모리와 시간을 줄인다
        self.model = CrossEncoder(
            spec.model_id,
            revision=spec.revision,
            device=device,
            model_kwargs={"dtype": "float16"},
        )

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        pairs = [(question, t) for t in texts]
        return self.model.predict(pairs, batch_size=8, show_progress_bar=False).tolist()


def group_by_article(rows: Sequence[dict]) -> dict[ArticleKey, list[dict]]:
    """청크를 조문별로 묶는다. 긴 조문은 조각이 여러 개다."""
    groups: dict[ArticleKey, list[dict]] = {}
    for r in rows:
        key = ArticleKey(r["law_id"], r["article_no"], r["branch_no"])
        groups.setdefault(key, []).append(r)
    return groups


def rerank(
    question: str,
    hits: Sequence[SearchHit],
    chunks: dict[ArticleKey, list[dict]],
    scorer: PairScorer,
) -> list[SearchHit]:
    """후보를 리랭커 점수 순서로 다시 세운다. 후보를 빼거나 더하지 않는다.

    벡터 검색이 고른 조각 하나가 아니라 그 조문의 조각을 모두 읽는다. 과태료 조문처럼 긴 조문은
    답이 다른 조각에 있을 수 있기 때문이다. 돌려주는 chunk_id도 점수가 가장 높은 조각으로 바꾼다.
    similarity는 벡터 검색의 값을 그대로 둔다. 리랭커 점수는 모델마다 눈금이 달라 섞지 않는다.
    """
    rows = [(hit, r) for hit in hits for r in chunks[hit.article]]
    if not rows:
        return []
    scores = scorer.score(question, [document_text(r) for _, r in rows])
    best: dict[ArticleKey, tuple[float, SearchHit]] = {}
    for (hit, r), score in zip(rows, scores, strict=True):
        if hit.article not in best or score > best[hit.article][0]:
            best[hit.article] = (score, replace(hit, chunk_id=r["chunk_id"]))
    # sorted는 점수가 같으면 원래 순서(벡터 검색 순위)를 지킨다
    return [hit for _, hit in sorted(best.values(), key=lambda x: -x[0])]
