"""평가셋으로 검색기를 채점하는 실행 스크립트.

한 줄 요약:
    질문마다 조문을 찾아 정답과 비교하고, Recall@k와 틀린 문항을 보여 준다. LLM은 쓰지 않는다.

실행 방법 (청크 파일이 먼저 있어야 한다: uv run scripts/build_chunks.py):
    uv run scripts/eval_retrieval.py                        # 기본 모델
    uv run scripts/eval_retrieval.py --model kure-v1        # 다른 모델과 비교
    uv run scripts/eval_retrieval.py --save eval/reports/baseline.json

최종용 문항은 마지막 비교 때만 쓴다. 문항별 결과를 보고 검색기를 고치면 시험 문제를 미리 본 셈이
되므로, 이 파일을 채점할 때는 평균 점수만 보여 주고 저장한다:
    uv run scripts/eval_retrieval.py --dataset eval/dataset/law_qa_final.jsonl

처음 실행하면 모델을 내려받는다(최대 약 2.3GB). 그 뒤로는 이 컴퓨터에 저장된 것을 쓴다.
저장하는 결과에는 문항 ID, 조문 번호, 점수만 들어간다. 법령 원문은 넣지 않는다.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from statistics import mean

from compliance_assistant.rag.evalset import load_questions
from compliance_assistant.rag.metrics import recall_at_k, reciprocal_rank
from compliance_assistant.rag.retrieval import (
    DEFAULT_MODEL,
    EMBEDDING_MODELS,
    Embedder,
    build_index,
    document_text,
    load_chunk_rows,
    open_client,
    search,
)

KS = (1, 3, 5, 10)
FINAL = "law_qa_final.jsonl"  # 마지막 비교에만 쓰는 문항 파일


def short(key) -> str:
    """조문 열쇠를 "011357:28:2"처럼 짧게 적는다."""
    return f"{key.law_id}:{key.article_no}:{key.branch_no}"


def main() -> None:
    ap = argparse.ArgumentParser(description="검색 평가 (이슈 #7)")
    ap.add_argument("--model", choices=EMBEDDING_MODELS, default=DEFAULT_MODEL)
    ap.add_argument("--dataset", type=Path, default=Path("eval/dataset/law_qa.jsonl"))
    ap.add_argument("--chunks", type=Path, default=Path("data/processed/chunks.jsonl"))
    ap.add_argument("--save", type=Path, help="결과를 JSON으로 저장할 파일")
    args = ap.parse_args()

    questions = load_questions(args.dataset)
    rows = load_chunk_rows(args.chunks)
    embedder = Embedder(EMBEDDING_MODELS[args.model])
    truncated = embedder.count_truncated([document_text(r) for r in rows])
    # 메모리에만 만든다. 평가할 때마다 새로 만들어야 옛 벡터가 섞이지 않는다
    collection = build_index(open_client(), "eval", rows, embedder)

    results = []
    for q in questions:
        hits = search(collection, embedder, q.question, top_k=max(KS))
        ranked = [h.article for h in hits]
        item = {
            "id": q.id,
            "type": q.type,
            "answers": [short(a) for a in q.answers],
            "top": [short(a) for a in ranked[:5]],
            "top_similarity": round(hits[0].similarity, 4),
        }
        if q.answers:  # 범위 밖 문항은 정답이 없어 Recall에서 뺀다
            item["recall"] = {str(k): recall_at_k(ranked, q.answers, k) for k in KS}
            item["rr"] = reciprocal_rank(ranked, q.answers)
            # 정답마다 몇 등인지. 10등 밖이면 None
            item["ranks"] = [ranked.index(a) + 1 if a in ranked else None for a in q.answers]
        results.append(item)

    print(f"모델 {args.model} / 청크 {len(rows)}개 / 길어서 잘린 청크 {truncated}개")
    summary = {}
    for kind in ("전체", "single", "multi"):
        group = [r for r in results if "recall" in r and kind in ("전체", r["type"])]
        scores = {f"recall@{k}": round(mean(r["recall"][str(k)] for r in group), 4) for k in KS}
        summary[kind] = {"n": len(group), **scores, "mrr": round(mean(r["rr"] for r in group), 4)}
        line = "  ".join(f"R@{k} {scores[f'recall@{k}']:.3f}" for k in KS)
        print(f"  {kind:6} ({len(group):2}문항)  {line}  MRR {summary[kind]['mrr']:.3f}")

    final = args.dataset.name == FINAL
    if final:
        print("최종용 문항이라 문항별 결과는 보여 주지 않습니다.")
    else:
        print("상위 5개에서 정답을 놓친 문항:")
        for r in results:
            if "recall" in r and r["recall"]["5"] < 1:
                print(f"  {r['id']} 정답 {r['answers']} 순위 {r['ranks']} / 상위 {r['top'][:3]}")
    inside = [r["top_similarity"] for r in results if "recall" in r]
    outside = [r["top_similarity"] for r in results if "recall" not in r]
    print(f"1등 유사도: 범위 안 {min(inside):.3f}~{max(inside):.3f}, 범위 밖 {sorted(outside)}")

    if args.save:
        report = {
            "model": asdict(embedder.spec),
            # 어떤 시험지와 어떤 청크로 낸 점수인지 나중에 확인할 수 있게 지문을 남긴다
            "dataset_sha256": hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
            "chunks_sha256": hashlib.sha256(args.chunks.read_bytes()).hexdigest(),
            "chunks": len(rows),
            "truncated_chunks": truncated,
            "summary": summary,
            "questions": [] if final else results,
        }
        args.save.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(report, ensure_ascii=False, indent=2)
        args.save.write_text(text + "\n", encoding="utf-8")
        print(f"저장: {args.save}")


if __name__ == "__main__":
    main()
