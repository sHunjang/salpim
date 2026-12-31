"""로컬 LLM이 쓴 문장에서 학습에 쓸 것을 고르는 스크립트 (이슈 #49).

실행: uv run scripts/select_training_data.py

순서:
    1) data/processed/training_raw.jsonl을 읽는다 (scripts/generate_training_data.py의 결과)
    2) 쓸 수 없는 문장을 규칙으로 뺀다: 길이, 개인정보 모양, 덜 채운 빈칸, 평가 문장과 비슷함,
       앞에서 고른 문장과 비슷함
    3) 라벨마다 같은 개수를 뽑아 training/synth/*.txt로 저장한다

왜 규칙으로만 고르는가:
    사람이나 Claude가 문장을 보고 고르거나 고치면, 학습 데이터에 그 판단이 섞인다 (결정 021).
    그래서 라벨이 어색한 문장도 그대로 남는다. 이 한계는 docs/training-data.md에 적었다.
"""

from __future__ import annotations

import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from compliance_assistant.training.dataset import (
    MAX_CHARS,
    MIN_CHARS,
    SAME_GROUP,
    clean_text,
    parse_source,
    private_hits,
    similarity,
)

RAW = Path("data/processed/training_raw.jsonl")
OUT = Path("training/synth")
EVAL = Path("eval/dataset")
TOO_CLOSE = 0.6  # 고른 문장끼리 이 이상 비슷하면 뒤에 나온 것을 뺀다
SEED = 49
# "[기간 명시]", "O년"처럼 모델이 채우지 않고 남긴 빈칸
_BLANK = re.compile(r"[\[\]]|[O○]+\s*(?:년|개월|일)")


def eval_sentences() -> list[str]:
    """채점에 쓰는 문장 전부. 학습 문장이 이것과 비슷하면 점수를 믿을 수 없다."""
    found = [
        e.text
        for name in ("clause_type", "tool_choice")
        for e in parse_source((EVAL / f"{name}.txt").read_text(encoding="utf-8"), name)
    ]
    for path in [*sorted(EVAL.glob("*_qa*.jsonl")), EVAL / "routing.jsonl"]:
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            found.append(clean_text(row.get("question") or row["text"]))
    return found


def why_not(text: str, chosen: list[str], held: list[str]) -> str | None:
    """쓸 수 없는 이유. 쓸 수 있으면 None."""
    if not MIN_CHARS <= len(text) <= MAX_CHARS:
        return "길이"
    if private_hits(text):
        return "개인정보 모양"
    # 별표로 시작하면 "어려운 문장" 표시로 잘못 읽힌다
    if _BLANK.search(text) or text.startswith("*"):
        return "빈칸·기호"
    if any(similarity(text, other) >= SAME_GROUP for other in held):
        return "평가 문장과 비슷함"
    if any(similarity(text, other) >= TOO_CLOSE for other in chosen):
        return "고른 문장과 비슷함"
    return None


def main() -> None:
    tasks = json.loads((OUT / "tasks.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in RAW.read_text(encoding="utf-8").splitlines()]
    held = eval_sentences()
    for name, task in tasks.items():
        chosen: list[str] = []
        by_label: dict[str, list[str]] = defaultdict(list)
        dropped: Counter[str] = Counter()
        mine = [r for r in rows if r["task"] == name]
        for row in mine:
            text = clean_text(row["text"])
            if reason := why_not(text, chosen, held):
                dropped[reason] += 1
                continue
            chosen.append(text)
            by_label[row["label"]].append(text)
        print(f"\n[{name}] {len(mine)}문장 → 쓸 수 있음 {len(chosen)}, 뺀 이유 {dict(dropped)}")
        print("  라벨별:", {label: len(by_label[label]) for label in task["labels"]})
        want = task["per_label"]
        short = [label for label in task["labels"] if len(by_label[label]) < want]
        if short:
            raise SystemExit(f"  {want}개가 안 되는 라벨: {short}")
        # 앞에서부터 자르면 뒤쪽 상황(은행, 채용 등)이 통째로 빠진다. 그래서 무작위로 뽑는다
        rng = random.Random(SEED)
        blocks = [
            "\n".join([f"[{label}]", *rng.sample(by_label[label], want)])
            for label in task["labels"]
        ]
        path = OUT / f"{name}.txt"
        path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
        print(f"  라벨당 {want}개 → {path}")


if __name__ == "__main__":
    main()
