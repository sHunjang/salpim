"""이름을 가린 결정문 조각을 법령과 따로 저장하고, 비슷한 사건을 찾는다.

왜 법령과 섞지 않는가:
    결정문은 같은 문장이 반복되는 긴 글이라, 섞으면 법령 질문의 검색 결과를 밀어낸다.
    답할 때도 "법에 이렇게 적혀 있다"와 "이런 사건이 있었다"는 구분해서 보여 줘야 한다.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from compliance_assistant.rag.rerank import PairScorer
from compliance_assistant.rag.retrieval import TextEncoder

COLLECTION = "decisions"


@dataclass(frozen=True)
class DecisionHit:
    """찾은 결정문 하나."""

    decision_id: str
    chunk_id: str  # 질문과 가장 가까운 조각
    kind: str
    decided_on: str | None
    similarity: float
    text: str


def build_decision_index(client: Any, rows: Sequence[dict], encoder: TextEncoder) -> Any:
    """조각을 벡터로 바꿔 저장한다. 같은 이름이 이미 있으면 오류가 난다 (조용히 섞지 않는다)."""
    collection = client.create_collection(
        COLLECTION, embedding_function=None, configuration={"hnsw": {"space": "cosine"}}
    )
    size = 500  # 한꺼번에 넣을 수 있는 양에 한도가 있어 나눠 넣는다
    for start in range(0, len(rows), size):
        part = rows[start : start + size]
        collection.add(
            ids=[r["chunk_id"] for r in part],
            embeddings=encoder.encode_documents([r["text"] for r in part]),
            documents=[r["text"] for r in part],
            metadatas=[
                # Chroma에는 None을 넣을 수 없어 의결일이 없으면 빈 글자로 둔다
                {
                    "decision_id": r["decision_id"],
                    "kind": r["kind"],
                    "decided_on": r["decided_on"] or "",
                }
                for r in part
            ],
        )
    return collection


def search_decisions(
    collection: Any, encoder: TextEncoder, question: str, top_k: int
) -> list[DecisionHit]:
    """가까운 결정문을 top_k건 찾는다. 한 결정문의 조각은 가장 가까운 것 하나만 남긴다."""
    result = collection.query(
        query_embeddings=encoder.encode_queries([question]),
        n_results=min(top_k * 10, collection.count()),
        include=["metadatas", "distances", "documents"],
    )
    hits: dict[str, DecisionHit] = {}
    columns = ("ids", "metadatas", "distances", "documents")
    for chunk_id, meta, distance, text in zip(*(result[c][0] for c in columns), strict=True):
        hit = DecisionHit(
            meta["decision_id"],
            chunk_id,
            meta["kind"],
            meta["decided_on"] or None,
            1 - distance,
            text,
        )
        hits.setdefault(hit.decision_id, hit)
    return list(hits.values())[:top_k]


def rerank_decisions(
    question: str, hits: Sequence[DecisionHit], scorer: PairScorer
) -> list[DecisionHit]:
    """후보 결정문을 리랭커 점수 순서로 다시 세운다. 결정문마다 가장 가까운 조각만 읽는다.

    법령과 달리 조각을 모두 읽지 않는다. 결정문은 조각이 많아 시간이 몇 배로 늘기 때문이다.
    """
    if not hits:
        return []
    scores = scorer.score(question, [h.text for h in hits])
    order = sorted(range(len(hits)), key=lambda i: -scores[i])
    return [hits[i] for i in order]
