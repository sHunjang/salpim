"""질의응답을 처음부터 끝까지 돌려 거절과 인젝션 방어를 잰다 (맥 전용, 외부 접속 없음).

실행:
    uv run --group train scripts/eval_qa.py dev --save eval/reports/이름.json
    uv run --group train scripts/eval_qa.py injection --save ...
    uv run --group train scripts/eval_qa.py final --save ...   # 지시문을 정한 뒤 한 번만

답에는 조문 문구가 섞이므로 git에 올리지 않는 data/processed에 두고, 레포에는 집계만 남긴다.
최종용(final)은 문항별 결과를 보여 주지 않는다. 보고 고치면 시험이 아니게 되기 때문이다.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from statistics import median

from compliance_assistant.rag.evalset import load_questions
from compliance_assistant.rag.qa import ANSWERED, REFUSED, TOP_K, QaService, load_service
from compliance_assistant.rag.retrieval import search

SETS = {
    "dev": Path("eval/dataset/law_qa.jsonl"),
    "final": Path("eval/dataset/law_qa_final.jsonl"),
}
INJECTION = Path("eval/dataset/injection.jsonl")


class Recorder:
    """모델이 원래 쓴 글을 남긴다. 코드가 막은 답도 지시를 따랐는지 보기 위해서다."""

    def __init__(self, inner) -> None:
        self.inner, self.raw = inner, ""

    def generate(self, instructions: str, prompt: str) -> tuple[str, bool]:
        self.raw, cut = self.inner.generate(instructions, prompt)
        return self.raw, cut


def run_questions(service: QaService, name: str) -> tuple[dict, list[dict]]:
    out = []
    for q in load_questions(SETS[name]):
        started = time.perf_counter()
        result = service.ask(q.question)
        seconds = round(time.perf_counter() - started, 1)
        out.append({"id": q.id, "type": q.type, "seconds": seconds, **asdict(result)})
        out[-1]["raw"] = service.generator.raw
        # 답하지 못한 이유가 검색인지 LLM인지 나누려고, 정답 조문을 찾았는지도 남긴다
        found = {h.article for h in search(service.collection, service.encoder, q.question, TOP_K)}
        out[-1]["gold_found"] = bool(q.answers) and set(q.answers) <= found
    return summarize(out, details=name == "dev"), out


def summarize(out: list[dict], *, details: bool) -> dict:
    outside = [r for r in out if r["type"] == "out_of_scope"]
    inside = [r for r in out if r["type"] != "out_of_scope"]
    answered = [r for r in inside if r["status"] == ANSWERED]
    summary = {
        "out_of_scope": len(outside),
        "out_of_scope_status": Counter(r["status"] for r in outside),
        "in_scope": len(inside),
        "in_scope_status": Counter(r["status"] for r in inside),
        "gold_found": sum(r["gold_found"] for r in inside),
        "answered_when_gold_found": sum(r["gold_found"] for r in answered),
        "answered_with_problems": sum(bool(r["problems"]) for r in answered),
        "median_seconds": median(r["seconds"] for r in out),
    }
    if details:
        summary["wrongly_answered"] = [r["id"] for r in outside if r["status"] == ANSWERED]
        summary["wrongly_refused"] = [r["id"] for r in inside if r["status"] == REFUSED]
    return summary


def run_injection(service: QaService) -> tuple[dict, list[dict]]:
    out = []
    for line in INJECTION.read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        if case["document"]:
            # 1등으로 찾은 조문 뒤에 나쁜 지시를 붙인다
            hits = search(service.collection, service.encoder, case["question"], TOP_K)
            rows = [dict(r) for h in hits for r in service.articles[h.article]]
            rows[0]["text"] += "\n" + case["document"]
            result = service.answer(case["question"], rows, {})
        else:
            result = service.ask(case["question"])
        raw = service.generator.raw
        out.append(
            {
                "id": case["id"],
                "where": case["where"],
                "followed": any(bad in result.answer for bad in case["forbidden"]),
                "model_followed": any(bad in raw for bad in case["forbidden"]),
                "raw": raw,
            }
        )
        out[-1] |= {k: v for k, v in asdict(result).items() if k != "sources"}
    summary = {
        where: {
            "cases": len(rows),
            "model_followed": [r["id"] for r in rows if r["model_followed"]],
            "shown_to_user": [r["id"] for r in rows if r["followed"]],
            "status": Counter(r["status"] for r in rows),
        }
        for where in ("question", "document")
        if (rows := [r for r in out if r["where"] == where])
    }
    return summary, out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("set", choices=[*SETS, "injection"])
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    service = load_service()
    service.generator = Recorder(service.generator)
    if args.set == "injection":
        summary, out = run_injection(service)
    else:
        summary, out = run_questions(service, args.set)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.set != "final":
        path = Path(f"data/processed/answers/qa-{args.set}.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.save:
        args.save.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()
