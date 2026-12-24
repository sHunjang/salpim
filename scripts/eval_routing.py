"""질문을 맞는 기능으로 보내는지 채점한다 (이슈 #44).

실행: uv run scripts/eval_routing.py [--save eval/reports/routing.json]

세 방법을 같은 문장으로 비교한다.
    기준: 임베딩에서 가장 가까운 기능 (파인튜닝 전 기준 점수와 같은 방법)
    규칙: 규칙이 정하지 못하면 법령 검색
    라우터: 규칙 + 임베딩 (실제로 쓰는 것)

묶음:
    held      학습 데이터의 검증·시험 48문장. 규칙을 만들 때 본 문장이라 점수가 부풀 수 있다
    law, decision  평가셋의 조정용 법령 질문 60개, 결정례 질문 20개. 역시 보고 만들었다
    law_final 최종용 법령 질문 40개. 개수만 세고 문항은 보여 주지 않는다
    model     규칙을 정한 뒤 로컬 LLM이 새로 쓴 80문장. 틀린 것을 보고 규칙을 고치지 않는다

"거절" 문장은 법령 검색으로 보내면 맞은 것으로 센다. 거절은 조문을 읽은 LLM이 한다.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from compliance_assistant.rag.retrieval import DEFAULT_MODEL, EMBEDDING_MODELS, Embedder
from compliance_assistant.routing.router import DECISION, LAW, REFUSE, Router, by_rule
from compliance_assistant.training.dataset import parse_source

DATA = Path("data/processed/training/tool_choice")
EVAL = Path("eval/dataset")


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def pairs(name: str) -> list[tuple[str, str]]:
    return [
        (r["messages"][1]["content"], r["messages"][2]["content"])
        for r in rows(DATA / f"{name}.jsonl")
    ]


def fold(tool: str) -> str:
    return LAW if tool == REFUSE else tool


def main() -> None:
    ap = argparse.ArgumentParser(description="도구 라우팅 채점")
    ap.add_argument("--save", type=Path)
    args = ap.parse_args()

    encoder = Embedder(EMBEDDING_MODELS[DEFAULT_MODEL], local_files_only=True)
    source = Path("training/synth/tool_choice.txt").read_text(encoding="utf-8")
    everything = [(e.text, e.label) for e in parse_source(source, "tool")]
    # held는 학습 묶음만 보고 풀고, 나머지는 서비스와 똑같이 150문장을 모두 본 라우터로 푼다
    studied, service = Router(encoder, pairs("train")), Router(encoder, everything)
    held = [(text, fold(label)) for text, label in pairs("valid") + pairs("test")]
    sets = {
        "held": (studied, held),
        "law": (service, [(r["question"], LAW) for r in rows(EVAL / "law_qa.jsonl")]),
        "decision": (
            service,
            [(r["question"], DECISION) for r in rows(EVAL / "decision_qa.jsonl")],
        ),
        "law_final": (service, [(r["question"], LAW) for r in rows(EVAL / "law_qa_final.jsonl")]),
        "model": (service, [(r["text"], r["tool"]) for r in rows(EVAL / "routing.jsonl")]),
    }
    report = {}
    for name, (router, items) in sets.items():
        score: Counter[str] = Counter()
        wrong: Counter[str] = Counter()
        for text, answer in items:
            score["embedding"] += fold(router.rank(text)[0][0]) == answer
            score["rule"] += (by_rule(text) or LAW) == answer
            choice = router.choose(text)
            score["router"] += choice.tool == answer
            if choice.tool != answer:
                score["suggested"] += choice.suggest == answer
                wrong[f"{answer} -> {choice.tool}"] += 1
        report[name] = {"n": len(items), **score, "wrong": dict(wrong)}
        print(name, report[name])
    if args.save:
        args.save.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
