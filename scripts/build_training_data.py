"""학습 문장을 검사하고 mlx-lm용 train/valid/test 파일로 저장하는 실행 스크립트.

한 줄 요약:
    training/synth/의 문장(로컬 LLM이 씀)은 train/valid로 나누고, eval/dataset/의 같은 이름 파일
    (Claude가 씀)은 통째로 test로 둔다. 문제가 없을 때만 data/processed/training/에 저장한다.

왜 시험 문장을 따로 두는가:
    쓴 쪽이 다르다. 학습 문장의 말버릇만 외운 모델은 다른 글쓴이의 문장에서 점수가 떨어진다.

실행 방법:
    uv run scripts/build_training_data.py           # 검사하고 저장
    uv run scripts/build_training_data.py --check   # 검사만

문제가 하나라도 있으면 저장하지 않고 고칠 곳을 모두 보여 준다.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

from compliance_assistant.rag.evalset import load_questions
from compliance_assistant.training.dataset import (
    SAME_GROUP,
    find_problems,
    parse_source,
    similarity,
    split,
    to_chat,
)

SOURCE = Path("training/synth")
TESTS = Path("eval/dataset")
RATIOS = {"train": 0.8, "valid": 0.2}


def system_prompt(task: dict) -> str:
    """과제 설명과 라벨 뜻을 한 글로 만든다. 학습할 때와 쓸 때 똑같은 글이어야 한다."""
    return "\n".join([task["instruction"], *(f"- {k}: {v}" for k, v in task["labels"].items())])


def main() -> None:
    ap = argparse.ArgumentParser(description="학습 데이터 검사와 분할")
    ap.add_argument("--out", type=Path, default=Path("data/processed/training"))
    ap.add_argument("--check", action="store_true", help="검사만 하고 저장하지 않는다")
    args = ap.parse_args()

    # 조정용과 최종용을 모두 본다. 어느 쪽이든 학습 문장과 겹치면 점수를 믿을 수 없다
    questions = [
        q.question
        for path in sorted(Path("eval/dataset").glob("law_qa*.jsonl"))
        for q in load_questions(path)
    ]
    tasks = json.loads((SOURCE / "tasks.json").read_text(encoding="utf-8"))
    ready = {}
    failed = False
    for name, task in tasks.items():
        source = (SOURCE / f"{name}.txt").read_text(encoding="utf-8")
        examples = parse_source(source, name.split("_")[0])
        problems = find_problems(examples, task["labels"], task["per_label"], questions)
        lengths = [len(e.text) for e in examples]
        print(f"\n[{name}] {len(examples)}문장, 라벨 {len(task['labels'])}개, ", end="")
        print(f"어려운 문장 {sum(e.hard for e in examples)}개, ", end="")
        print(f"길이 {min(lengths)}~{max(lengths)}자(중앙값 {median(lengths):g})")
        for p in problems:
            print("  고칠 곳:", p)
        failed |= bool(problems)

        parts = split(examples, RATIOS)
        tests = parse_source((TESTS / f"{name}.txt").read_text(encoding="utf-8"), "test")
        if unknown := {e.label for e in tests} ^ set(task["labels"]):
            print("  고칠 곳: 시험 문장의 라벨이 과제와 다름", unknown)
            failed = True
        parts["test"] = tests
        for part, items in parts.items():
            per = Counter(e.label for e in items)
            hard = sum(e.hard for e in items)
            print(
                f"  {part:5} {len(items):3}문장 (라벨당 {min(per.values())}~{max(per.values())}, ",
                end="",
            )
            print(f"어려운 문장 {hard})")
        # 시험 문장과 가장 비슷한 학습·검증 문장. 비슷하면 외운 것을 실력으로 착각한다
        closest = max(similarity(a.text, b.text) for a in tests for b in examples)
        print(f"  시험 문장과의 최대 유사도 {closest:.2f}")
        failed |= closest >= SAME_GROUP
        ready[name] = (system_prompt(task), parts)

    if failed:
        raise SystemExit("\n고칠 곳이 있어 저장하지 않았습니다.")
    if args.check:
        return
    for name, (system, parts) in ready.items():
        folder = args.out / name
        folder.mkdir(parents=True, exist_ok=True)
        for part, items in parts.items():
            lines = [json.dumps(to_chat(e, system), ensure_ascii=False) for e in items]
            (folder / f"{part}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n저장: {args.out}")


if __name__ == "__main__":
    main()
