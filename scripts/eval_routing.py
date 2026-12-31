"""질문을 맞는 기능으로 보내는지 채점한다 (이슈 #44).

실행: uv run scripts/eval_routing.py [--save eval/reports/routing.json]

세 방법을 같은 문장으로 비교한다.
    기준: 임베딩에서 가장 가까운 기능 (파인튜닝 전 기준 점수와 같은 방법)
    규칙: 규칙이 정하지 못하면 법령 검색
    라우터: 규칙 + 임베딩 (실제로 쓰는 것)

묶음:
    claude    Claude가 쓴 150문장(eval/dataset/tool_choice.txt). 규칙을 만들 때 일부를 봤고,
              결정 021 전에는 라우터의 예시였다. 규칙 점수는 부풀 수 있다
    law, decision  평가셋의 조정용 법령 질문 60개, 결정례 질문 20개. 역시 보고 만들었다
    law_final 최종용 법령 질문 40개. 개수만 세고 문항은 보여 주지 않는다
    model     규칙을 정한 뒤 로컬 LLM이 새로 쓴 80문장. 틀린 것을 보고 규칙을 고치지 않는다
              지금은 라우터의 예시도 같은 LLM이 써서, 임베딩 점수는 말투가 비슷한 덕을 볼 수 있다

"거절" 문장은 법령 검색으로 보내면 맞은 것으로 센다. 거절은 조문을 읽은 LLM이 한다.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from compliance_assistant.rag.retrieval import DEFAULT_MODEL, EMBEDDING_MODELS, Embedder
from compliance_assistant.routing.assistant import EXAMPLES
from compliance_assistant.routing.router import DECISION, LAW, REFUSE, Router, by_rule
from compliance_assistant.training.dataset import parse_source

EVAL = Path("eval/dataset")


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def pairs(path: Path) -> list[tuple[str, str]]:
    return [(e.text, e.label) for e in parse_source(path.read_text(encoding="utf-8"), "tool")]


def fold(tool: str) -> str:
    return LAW if tool == REFUSE else tool


def main() -> None:
    ap = argparse.ArgumentParser(description="도구 라우팅 채점")
    ap.add_argument("--save", type=Path)
    args = ap.parse_args()

    encoder = Embedder(EMBEDDING_MODELS[DEFAULT_MODEL], local_files_only=True)
    router = Router(encoder, pairs(EXAMPLES))  # 서비스와 똑같은 예시를 쓴다
    sets = {
        "claude": [(text, fold(label)) for text, label in pairs(EVAL / "tool_choice.txt")],
        "law": [(r["question"], LAW) for r in rows(EVAL / "law_qa.jsonl")],
        "decision": [(r["question"], DECISION) for r in rows(EVAL / "decision_qa.jsonl")],
        "law_final": [(r["question"], LAW) for r in rows(EVAL / "law_qa_final.jsonl")],
        "model": [(r["text"], r["tool"]) for r in rows(EVAL / "routing.jsonl")],
    }
    report = {}
    for name, items in sets.items():
        score: Counter[str] = Counter()
        wrong: Counter[str] = Counter()
        for text, answer in items:
            score["embedding"] += fold(router.rank(text)[0][0]) == answer
            score["rule"] += (by_rule(text) or LAW) == answer
            choice = router.choose(text)
            score["router"] += choice.tool == answer
            # 맞게 보냈는데 다른 기능을 제안한 수. 답 아래에 엉뚱한 안내가 보인다
            score["needless_suggest"] += choice.tool == answer and choice.suggest is not None
            if choice.tool != answer:
                score["suggested"] += choice.suggest == answer
                wrong[f"{answer} -> {choice.tool}"] += 1
        report[name] = {"n": len(items), **score, "wrong": dict(wrong)}
        print(name, report[name])
    if args.save:
        args.save.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
