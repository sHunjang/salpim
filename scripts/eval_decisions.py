"""결정례 검색을 채점하는 실행 스크립트 (이슈 #25).

실행 방법 (먼저 uv run scripts/build_decision_chunks.py):
    uv run scripts/eval_decisions.py --reranker qwen3-0.6b --save eval/reports/decisions.json

문항은 결정문 한 건의 사건을 일상 말로 바꾼 것이고, 정답은 그 결정문 번호다.
비슷한 다른 사건을 찾아도 틀린 것으로 세므로, 점수는 실제 쓸모보다 낮게 나올 수 있다.
저장하는 결과에는 번호와 점수만 들어간다. 결정문 내용은 넣지 않는다.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from statistics import mean, median

from compliance_assistant.rag.decision_search import (
    build_decision_index,
    rerank_decisions,
    search_decisions,
)
from compliance_assistant.rag.metrics import recall_at_k, reciprocal_rank
from compliance_assistant.rag.rerank import CANDIDATES, RERANKERS, Reranker
from compliance_assistant.rag.retrieval import (
    DEFAULT_MODEL,
    EMBEDDING_MODELS,
    Embedder,
    load_chunk_rows,
    open_client,
)

DATASET = Path("eval/dataset/decision_qa.jsonl")
CHUNKS = Path("data/processed/decision_chunks.jsonl")
KS = (1, 3, 5, 10)


def score(ranked: dict[str, list[str]], questions: list[dict]) -> dict[str, float]:
    """질문별 순위를 받아 평균 점수를 낸다."""
    result = {
        f"recall@{k}": round(
            mean(recall_at_k(ranked[q["id"]], q["answers"], k) for q in questions), 3
        )
        for k in KS
    }
    result["mrr"] = round(
        mean(reciprocal_rank(ranked[q["id"]], q["answers"]) for q in questions), 3
    )
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="결정례 검색 채점 (이슈 #25)")
    ap.add_argument("--reranker", choices=sorted(RERANKERS))
    ap.add_argument("--save", type=Path)
    args = ap.parse_args()

    questions = load_chunk_rows(DATASET)
    rows = load_chunk_rows(CHUNKS)
    known = {r["decision_id"] for r in rows}
    if missing := [q["id"] for q in questions if not set(q["answers"]) <= known]:
        raise SystemExit(f"정답 결정문이 조각 파일에 없는 문항: {missing}")

    encoder = Embedder(EMBEDDING_MODELS[DEFAULT_MODEL])
    start = time.perf_counter()
    collection = build_decision_index(open_client(), rows, encoder)
    print(f"색인 {len(rows)}조각, {time.perf_counter() - start:.0f}초", flush=True)

    hits = {
        q["id"]: search_decisions(collection, encoder, q["question"], CANDIDATES) for q in questions
    }
    ranked = {"vector": {i: [h.decision_id for h in found] for i, found in hits.items()}}
    seconds = []
    if args.reranker:
        scorer = Reranker(RERANKERS[args.reranker])
        ranked[args.reranker] = {}
        for q in questions:
            start = time.perf_counter()
            found = rerank_decisions(q["question"], hits[q["id"]], scorer)
            seconds.append(time.perf_counter() - start)
            ranked[args.reranker][q["id"]] = [h.decision_id for h in found]

    report = {
        "chunks_sha256": hashlib.sha256(CHUNKS.read_bytes()).hexdigest(),
        "decisions": len(known),
        "questions": len(questions),
        "scores": {name: score(r, questions) for name, r in ranked.items()},
        "rerank_seconds_median": round(median(seconds), 2) if seconds else None,
        # 정답의 순위. 후보 20건 안에 없으면 null
        "first_rank": {
            name: {
                q["id"]: next((n for n, d in enumerate(r[q["id"]], 1) if d in q["answers"]), None)
                for q in questions
            }
            for name, r in ranked.items()
        },
    }
    print(json.dumps(report, ensure_ascii=False, indent=1))
    if args.save:
        args.save.write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
