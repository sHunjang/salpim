"""저장해 둔 LLM 답변에 인용 검증기를 돌리는 스크립트 (이슈 #21).

한 줄 요약:
    compare_answers.py가 만든 답변마다 틀린 인용과 숫자를 찾고, 손으로 채점한 결과와 비교한다.

실행 방법 (먼저 scripts/compare_answers.py generate, LLM은 돌리지 않는다):
    uv run scripts/check_citations.py
    uv run scripts/check_citations.py --save eval/reports/citations.json

두 점수의 뜻:
    인용 정확도 : 답변에 나온 인용 중 근거 조문에 실제로 있는 것의 비율
    채점과 비교 : 사람이나 Claude가 "인용 번호 오류(N)"로 적은 답을 검증기가 얼마나 찾았는지
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from compliance_assistant.rag.citations import Evidence, check_answer
from compliance_assistant.rag.evalset import ArticleKey, load_questions
from compliance_assistant.rag.retrieval import load_chunk_rows

ANSWERS = Path("data/processed/answers")


def main() -> None:
    ap = argparse.ArgumentParser(description="인용 검증 (이슈 #21)")
    ap.add_argument("--save", type=Path)
    args = ap.parse_args()

    rows = load_chunk_rows(Path("data/processed/chunks.jsonl"))
    corpus = Evidence(rows)
    evidence = {
        q.id: Evidence(
            r for r in rows if ArticleKey(r["law_id"], r["article_no"], r["branch_no"]) in q.answers
        )
        for q in load_questions(Path("eval/dataset/law_qa.jsonl"))
    }
    grades: dict[tuple[str, str], str] = {}  # (모델, 질문) → 채점 기호
    if (ANSWERS / "grades.json").exists():
        key = json.loads((ANSWERS / "key.json").read_text(encoding="utf-8"))
        marks = json.loads((ANSWERS / "grades.json").read_text(encoding="utf-8"))
        grades = {(m, q): marks[q][x] for q, names in key.items() for x, m in names.items()}

    summary = {}
    for path in sorted(ANSWERS.glob("*.json")):
        if path.stem in ("key", "grades"):
            continue
        total = good = 0
        problems: dict[str, list[str]] = {}
        hit = missed = extra = 0
        for a in json.loads(path.read_text(encoding="utf-8")):
            report = check_answer(a["answer"], evidence[a["id"]], a["question"], corpus)
            total += len(report.citations)
            good += len(report.citations) - len(report.bad_citations)
            if report.problems:
                problems[a["id"]] = report.problems
            wrong = "N" in grades.get((path.stem, a["id"]), "")
            hit += wrong and bool(report.bad_citations)
            missed += wrong and not report.bad_citations
            extra += not wrong and bool(report.bad_citations)
        summary[path.stem] = {
            "citations": total,
            "citation_accuracy": round(good / total, 4) if total else None,
            "answers_with_problems": len(problems),
            "graded_wrong_found": hit,
            "graded_wrong_missed": missed,
            "found_but_not_graded": extra,
            "problems": problems,
        }
        print(path.stem, {k: v for k, v in summary[path.stem].items() if k != "problems"})
        for question, found in problems.items():
            print(f"   {question} [{grades.get((path.stem, question), '')}] {found}")
    if args.save:
        text = json.dumps(summary, ensure_ascii=False, indent=1)
        args.save.write_text(text + "\n", encoding="utf-8")
        print(f"저장: {args.save}")


if __name__ == "__main__":
    main()
