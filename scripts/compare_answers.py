"""로컬 LLM 후보의 법령 답변을 이름을 가리고 비교하는 스크립트 (이슈 #19).

한 줄 요약:
    같은 질문과 정답 조문을 주고 답을 쓰게 한 뒤, 누가 썼는지 모르게 섞어서 채점하고 집계한다.

실행 방법 (순서대로, 맥 전용):
    uv run --group train scripts/compare_answers.py generate gemma-4-e4b   # 모델마다 한 번씩
    uv run --group train scripts/compare_answers.py blind gemma-4-e4b qwen3.5-4b
    # blind.md를 읽고 grades.json에 채점을 적는다. 예) {"law-001": {"A": "G", "B": ""}}
    uv run --group train scripts/compare_answers.py score

채점 기호 (한 답에 여러 개 적을 수 있고, 문제가 없으면 빈 글자):
    G 문장 오류 / S 띄어쓰기 오류 / C 내용이 조문과 다르거나 핵심을 빠뜨림
    N 인용 번호가 틀림 / X 조문 번호를 적지 않음

왜 정답 조문을 직접 넣는가:
    검색이 틀리면 LLM이 좋아도 답할 수 없다. 여기서는 LLM의 실력만 보려고 검색을 뺐다.

주의:
    답변에는 조문 문구가 섞이므로 git에 올리지 않는 data/processed에 둔다. 레포에는 집계만 남긴다.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import mean

from benchmark_llm import MODELS

WORK = Path("data/processed/answers")
MARKS = {"G": "문장", "S": "띄어쓰기", "C": "내용", "N": "인용 번호", "X": "조문 번호 없음"}
ASK = (
    "아래 조문만 근거로 질문에 한국어로 답한다. 근거가 된 조문 번호를 함께 적는다. "
    "조문에 없는 내용은 모른다고 답한다. 3~4문장으로 답한다."
)


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def generate(name: str) -> None:
    """범위 안 질문 전부에 답을 쓰게 한다. 늘 확률이 가장 높은 토큰을 고르므로 다시 해도 같다."""
    from mlx_lm import load, stream_generate

    from compliance_assistant.rag.evalset import ArticleKey, load_questions
    from compliance_assistant.rag.retrieval import load_chunk_rows

    repo, revision = MODELS[name]
    model, tokenizer = load(repo, revision=revision)
    rows = load_chunk_rows(Path("data/processed/chunks.jsonl"))
    answers = []
    for q in load_questions(Path("eval/dataset/law_qa.jsonl")):
        # 처음 비교(#19)와 같은 20문항만 쓴다. 뒤에 늘린 문항을 섞으면 그때 점수와 비교할 수 없다
        if q.id > "law-020":
            continue
        # 긴 조문은 여러 조각으로 나뉘어 있으므로 같은 조문의 조각을 모두 넣는다
        context = "\n\n".join(
            f"{r['law_name']} {r['text']}"
            for r in rows
            if ArticleKey(r["law_id"], r["article_no"], r["branch_no"]) in q.answers
        )
        messages = [{"role": "user", "content": f"{ASK}\n\n{context}\n\n질문: {q.question}"}]
        prompt = tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, enable_thinking=False
        )
        t0 = time.perf_counter()
        parts = list(stream_generate(model, tokenizer, prompt, max_tokens=350))
        answers.append(
            {
                "id": q.id,
                "question": q.question,
                "answer": "".join(p.text for p in parts),
                "seconds": round(time.perf_counter() - t0, 1),
                "finish": parts[-1].finish_reason,  # length면 길이 제한에 걸려 끊긴 답이다
            }
        )
    write(WORK / f"{name}.json", answers)
    print(f"{name}: {len(answers)}개, 답 하나에 평균 {mean(a['seconds'] for a in answers):.1f}초")


def blind(names: list[str]) -> None:
    """질문마다 답의 순서를 섞어 A, B, C로만 보여 준다. 누가 썼는지는 key.json에 따로 둔다."""
    if (WORK / "grades.json").exists():
        # 다시 섞으면 이미 적은 채점이 다른 모델의 것이 된다
        raise SystemExit("grades.json이 이미 있습니다. 새로 하려면 먼저 다른 이름으로 옮기세요")
    answers = {n: read(WORK / f"{n}.json") for n in names}
    key, lines = {}, []
    for items in zip(*answers.values(), strict=True):
        if len({x["id"] for x in items}) != 1:
            raise SystemExit("모델마다 질문이 다릅니다. generate를 다시 실행하세요")
        order = random.sample(range(len(names)), len(names))
        key[items[0]["id"]] = {"ABCDEFGH"[i]: names[j] for i, j in enumerate(order)}
        lines.append(f"\n## {items[0]['id']} {items[0]['question']}")
        lines += [f"\n[{'ABCDEFGH'[i]}] {items[j]['answer']}" for i, j in enumerate(order)]
    write(WORK / "key.json", key)
    (WORK / "blind.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{WORK / 'blind.md'}를 읽고 {WORK / 'grades.json'}에 채점을 적으세요")


def tally(key: dict, grades: dict) -> dict[str, dict]:
    """모델마다 기호별 답의 수를 센다. 빠진 채점이나 모르는 기호가 있으면 멈춘다."""
    flags: dict[str, dict[str, str]] = {}
    for question, letters in key.items():
        if set(grades.get(question, {})) != set(letters):
            raise ValueError(f"{question}: 채점이 빠졌거나 남습니다")
        for letter, name in letters.items():
            marks = grades[question][letter]
            if unknown := set(marks) - set(MARKS):
                raise ValueError(f"{question} {letter}: 모르는 기호 {sorted(unknown)}")
            flags.setdefault(name, {})[question] = marks
    result = {}
    for name, by_question in flags.items():
        counts = Counter(m for marks in by_question.values() for m in set(marks))
        result[name] = {label: counts[m] for m, label in MARKS.items()}
        result[name]["문장·내용·인용 오류 없음"] = sum(
            not set(marks) & set("GCN") for marks in by_question.values()
        )
        result[name]["flags"] = {q: marks for q, marks in by_question.items() if marks}
    return result


def score(grader: str, out: Path) -> None:
    result = tally(read(WORK / "key.json"), read(WORK / "grades.json"))
    for name, row in result.items():
        row["mean_seconds"] = round(mean(a["seconds"] for a in read(WORK / f"{name}.json")), 1)
        print(name, {k: v for k, v in row.items() if k != "flags"})
    path = out / f"{date.today().isoformat()}-korean-answers.json"
    write(path, {"grader": grader, "marks": MARKS, "models": result})
    print(f"저장: {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description="법령 답변 비교 (이슈 #19)")
    sub = ap.add_subparsers(dest="step", required=True)
    sub.add_parser("generate").add_argument("model", choices=MODELS)
    sub.add_parser("blind").add_argument("models", nargs="+", choices=MODELS)
    s = sub.add_parser("score")
    s.add_argument("--grader", required=True, help="누가 채점했는지. 사람 검수 여부도 적는다")
    s.add_argument("--out", type=Path, default=Path("eval/reports"))
    args = ap.parse_args()
    if args.step == "generate":
        generate(args.model)
    elif args.step == "blind":
        blind(args.models)
    else:
        score(args.grader, args.out)


if __name__ == "__main__":
    main()
