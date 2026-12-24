"""이름을 가린 결정문 조각을 법령과 따로 저장하고, 비슷한 사건을 찾는다.

왜 법령과 섞지 않는가:
    결정문은 같은 문장이 반복되는 긴 글이라, 섞으면 법령 질문의 검색 결과를 밀어낸다.
    답할 때도 "법에 이렇게 적혀 있다"와 "이런 사건이 있었다"는 구분해서 보여 줘야 한다.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from compliance_assistant.rag.rerank import PairScorer
from compliance_assistant.rag.retrieval import EmbeddingSpec, TextEncoder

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


def vector_key(rows: Sequence[dict], spec: EmbeddingSpec) -> str:
    """조각의 글과 임베딩 모델이 그대로인지 확인할 지문. 하나라도 바뀌면 값이 달라진다."""
    digest = hashlib.sha256(repr(spec).encode())
    for r in rows:
        digest.update(f"\0{r['chunk_id']}\0{r['text']}".encode())
    return digest.hexdigest()


def save_vectors(path: Path, key: str, vectors: Sequence[Sequence[float]]) -> None:
    # 다 쓴 뒤에 이름을 바꾼다. 쓰다가 끊겨도 깨진 파일이 제자리에 남지 않는다
    partial = path.with_name(f"partial-{path.name}")
    np.savez(partial, key=np.array(key), vectors=np.asarray(vectors, dtype=np.float32))
    partial.replace(path)


def load_vectors(path: Path, key: str) -> list[list[float]]:
    """미리 만들어 둔 벡터를 읽는다. 다른 글이나 모델로 만든 것이면 쓰지 않고 오류를 낸다."""
    with np.load(path, allow_pickle=False) as saved:
        if str(saved["key"]) != key:
            raise ValueError("벡터가 지금 조각과 다릅니다. scripts/build_decision_vectors.py 실행")
        return saved["vectors"].tolist()


def build_decision_index(
    client: Any,
    rows: Sequence[dict],
    encoder: TextEncoder,
    vectors: Sequence[Sequence[float]] | None = None,
) -> Any:
    """조각을 벡터로 바꿔 저장한다. 같은 이름이 이미 있으면 오류가 난다 (조용히 섞지 않는다).

    vectors를 주면 새로 계산하지 않는다. 2천 조각이 넘어 계산에 1분 이상 걸린다.
    """
    collection = client.create_collection(
        COLLECTION, embedding_function=None, configuration={"hnsw": {"space": "cosine"}}
    )
    size = 500  # 한꺼번에 넣을 수 있는 양에 한도가 있어 나눠 넣는다
    for start in range(0, len(rows), size):
        part = rows[start : start + size]
        collection.add(
            ids=[r["chunk_id"] for r in part],
            embeddings=vectors[start : start + size]
            if vectors is not None
            else encoder.encode_documents([r["text"] for r in part]),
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
