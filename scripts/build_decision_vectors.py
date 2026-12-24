"""결정문 조각의 벡터를 미리 계산해 저장한다 (이슈 #44).

실행 (먼저 uv run scripts/build_decision_chunks.py): uv run scripts/build_decision_vectors.py

서버를 켤 때마다 계산하면 오래 걸려서 한 번만 한다. 저장 위치는 git에서 제외된 data/processed다.
이 파일이 없으면 서비스는 결정례 검색 없이 켜진다. 공개 데모에는 일부러 넣지 않는다.
"""

from __future__ import annotations

import time

from compliance_assistant.rag.decision_search import save_vectors, vector_key
from compliance_assistant.rag.retrieval import (
    DEFAULT_MODEL,
    EMBEDDING_MODELS,
    Embedder,
    load_chunk_rows,
)
from compliance_assistant.routing.assistant import DECISION_CHUNKS, DECISION_VECTORS


def main() -> None:
    rows = load_chunk_rows(DECISION_CHUNKS)
    spec = EMBEDDING_MODELS[DEFAULT_MODEL]
    start = time.perf_counter()
    vectors = Embedder(spec).encode_documents([r["text"] for r in rows])
    save_vectors(DECISION_VECTORS, vector_key(rows, spec), vectors)
    print(f"{len(rows)}조각, {time.perf_counter() - start:.0f}초 → {DECISION_VECTORS}")


if __name__ == "__main__":
    main()
