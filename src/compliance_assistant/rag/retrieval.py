"""조문 청크를 벡터로 바꿔 저장하고, 질문과 뜻이 가까운 조문을 찾는다.

한 줄 요약:
    글을 숫자 목록(벡터)으로 바꾸면 뜻이 비슷한 글끼리 가까워진다. 그 거리로 조문을 찾는다.

처리 순서:
    1) Embedder    : 글 → 벡터. 문서와 질문에 모델이 요구하는 머리말을 붙인다
    2) build_index : 모든 청크를 벡터로 바꿔 ChromaDB에 저장한다
    3) search      : 질문을 벡터로 바꿔 가까운 청크를 찾고, 조문 단위로 합친다

외부 서버를 부르지 않는다. 모델은 처음 한 번 내려받은 뒤 이 컴퓨터에서만 돈다.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import chromadb
from chromadb.config import Settings

from compliance_assistant.rag.evalset import ArticleKey


@dataclass(frozen=True)
class EmbeddingSpec:
    """임베딩 모델 하나의 설정. revision으로 버전을 고정해야 나중에 같은 점수가 나온다."""

    model_id: str
    revision: str
    query_prefix: str = ""  # 질문 앞에 붙일 말
    document_prefix: str = ""  # 문서 앞에 붙일 말


# e5 계열은 "query: ", "passage: "를 붙여 학습했으므로 쓸 때도 붙여야 제 성능이 나온다 (모델 카드)
EMBEDDING_MODELS = {
    "e5-small": EmbeddingSpec(
        "intfloat/multilingual-e5-small",
        "614241f622f53c4eeff9890bdc4f31cfecc418b3",
        query_prefix="query: ",
        document_prefix="passage: ",
    ),
    "bge-m3": EmbeddingSpec("BAAI/bge-m3", "5617a9f61b028005a4858fdac845db406aefb181"),
    "kure-v1": EmbeddingSpec("nlpai-lab/KURE-v1", "713cb98d202144a8b153da9fe023a4304a7fd097"),
}
DEFAULT_MODEL = "bge-m3"


class TextEncoder(Protocol):
    """글 목록을 벡터 목록으로 바꾸는 것이면 무엇이든 된다. 테스트에서는 가짜를 넣는다."""

    def encode_queries(self, texts: Sequence[str]) -> list[list[float]]: ...

    def encode_documents(self, texts: Sequence[str]) -> list[list[float]]: ...


class Embedder:
    """sentence-transformers로 실제 모델을 돌린다."""

    def __init__(
        self,
        spec: EmbeddingSpec,
        *,
        device: str | None = None,
        local_files_only: bool = False,  # True면 내려받지 않는다 (서비스용)
    ) -> None:
        # 불러오는 데 몇 초 걸리므로, 실제로 쓸 때만 가져온다 (테스트가 느려지지 않게)
        from sentence_transformers import SentenceTransformer

        self.spec = spec
        self.model = SentenceTransformer(
            spec.model_id,
            revision=spec.revision,
            device=device,
            local_files_only=local_files_only,
        )

    def _encode(self, texts: Sequence[str], prefix: str) -> list[list[float]]:
        # normalize: 벡터 길이를 1로 맞춘다. 그러면 방향(뜻)만 비교하게 된다
        vectors = self.model.encode(
            [prefix + t for t in texts], normalize_embeddings=True, batch_size=8
        )
        return vectors.tolist()

    def encode_queries(self, texts: Sequence[str]) -> list[list[float]]:
        return self._encode(texts, self.spec.query_prefix)

    def encode_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._encode(texts, self.spec.document_prefix)

    def count_truncated(self, texts: Sequence[str]) -> int:
        """모델이 읽을 수 있는 길이를 넘어 뒷부분이 잘리는 글의 수."""
        limit = self.model.max_seq_length or 0
        tokenizer: Any = self.model.tokenizer
        prefix = self.spec.document_prefix
        return sum(len(tokenizer.encode(prefix + t, verbose=False)) > limit for t in texts)


@dataclass(frozen=True)
class SearchHit:
    """검색된 조문 하나."""

    article: ArticleKey
    chunk_id: str  # 이 조문에서 질문과 가장 가까운 조각
    similarity: float  # 1에 가까울수록 비슷하다


def load_chunk_rows(path: Path) -> list[dict]:
    """build_chunks.py가 만든 JSONL을 읽는다."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def document_text(row: dict) -> str:
    """벡터로 바꿀 글. 맨 앞에 법령 이름을 붙인다.

    법과 시행령에는 제목이 같은 조문이 있다("인공지능 투명성 확보 의무").
    본문만으로는 어느 쪽인지 구분할 수 없어서 이름을 넣는다.
    """
    return f"{row['law_name']}\n{row['text']}"


def open_client(path: Path | None = None) -> Any:
    """ChromaDB를 연다. 경로가 없으면 메모리에만 만든다 (평가와 테스트용)."""
    settings = Settings(anonymized_telemetry=False)  # 사용 통계를 외부로 보내지 않는다
    if path is None:
        return chromadb.EphemeralClient(settings=settings)
    return chromadb.PersistentClient(path=str(path), settings=settings)


def build_index(client: Any, name: str, rows: Sequence[dict], encoder: TextEncoder) -> Any:
    """청크를 벡터로 바꿔 저장하고 컬렉션(저장 묶음)을 돌려준다.

    같은 이름이 이미 있으면 오류가 난다. 다른 모델이나 청크로 만든 벡터가 섞이면
    오류 없이 엉뚱한 결과가 나오므로, 조용히 덮어쓰지 않는다.
    """
    collection = client.create_collection(
        name,
        embedding_function=None,  # 벡터는 직접 만들어 넣는다. Chroma의 기본 모델을 쓰지 않는다
        configuration={"hnsw": {"space": "cosine"}},  # 방향으로 거리를 잰다
    )
    collection.add(
        ids=[r["chunk_id"] for r in rows],
        embeddings=encoder.encode_documents([document_text(r) for r in rows]),
        documents=[r["text"] for r in rows],
        metadatas=[
            {
                "law_id": r["law_id"],
                "article_no": r["article_no"],
                "branch_no": r["branch_no"],
                "effective_date": r["effective_date"],
            }
            for r in rows
        ],
    )
    return collection


def search(collection: Any, encoder: TextEncoder, question: str, top_k: int) -> list[SearchHit]:
    """질문과 가까운 조문을 top_k개 찾는다. 같은 조문의 조각은 가장 가까운 것 하나만 남긴다.

    조각을 top_k개만 가져오면 합친 뒤 조문 수가 모자랄 수 있어서 넉넉히 가져온다.
    """
    result = collection.query(
        query_embeddings=encoder.encode_queries([question]),
        n_results=min(top_k * 5, collection.count()),
        include=["metadatas", "distances"],
    )
    hits: dict[ArticleKey, SearchHit] = {}
    for chunk_id, meta, distance in zip(
        result["ids"][0], result["metadatas"][0], result["distances"][0], strict=True
    ):
        key = ArticleKey(meta["law_id"], meta["article_no"], meta["branch_no"])
        # setdefault: 처음 나온 것(가장 가까운 조각)만 남는다. cosine 거리 = 1 - 비슷한 정도
        hits.setdefault(key, SearchHit(key, chunk_id, 1 - distance))
    return list(hits.values())[:top_k]
