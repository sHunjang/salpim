"""LoRA 학습 전, 학습 후, 임베딩 방식을 같은 문장으로 비교하는 스크립트 (이슈 #50, 맥 전용).

실행 (먼저 uv run --group train scripts/train_lora.py --all):
    uv run --group train scripts/eval_lora.py valid   # 검증 문장으로 쓸 어댑터를 고른다
    uv run --group train scripts/eval_lora.py test    # 고른 것만 시험 문장으로 한 번 채점한다
    uv run --group train scripts/eval_lora.py router  # 라우터를 채점한 문장을 그대로 풀어 비교한다

규칙 (시험 문장을 열기 전에 정했다):
    - 기본 점수는 "라벨 이름만 쓸 수 있게 제한한 답"의 매크로 F1이다. 학습 전 모델이 형식을 못 지켜
      손해 보는 일을 막는다. 제한하지 않은 답의 점수도 함께 적는다
    - 검증 점수가 같으면 바퀴 수가 적은 것, 그다음 학습률이 낮은 것을 고른다
    - 임베딩보다 낫다고 말하려면 점수 차이의 95% 범위가 0보다 커야 한다
    - test는 결과 파일이 이미 있으면 멈춘다. 결과를 보고 고쳐 다시 재면 점수를 믿을 수 없다
"""

from __future__ import annotations

import argparse
import copy
import json
import time
from pathlib import Path
from statistics import median

from baseline_training_data import centroid, load, macro_f1
from benchmark_llm import MAX_TOKENS, MODELS, only_labels
from train_lora import BATCH, DATA, EPOCHS, LAYERS, LORA, OUT, RATES, TASKS

from compliance_assistant.training.answers import read_label
from compliance_assistant.training.compare import difference_range, only_one_right

REPORTS = Path("eval/reports")
VALID, TEST = REPORTS / "lora-valid.json", REPORTS / "lora-test.json"
ROUTER = REPORTS / "lora-router.json"


def solve(model, tokenizer, system: str, texts: list[str], names: list[str]) -> dict:
    """모든 문장을 두 번(제한한 답, 자유로운 답) 푼다. 늘 가장 그럴듯한 토큰을 고른다."""
    import mlx.core as mx
    from mlx_lm import stream_generate
    from mlx_lm.models.cache import make_prompt_cache

    def encode(text: str) -> list[int]:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": text}]
        return tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, enable_thinking=False
        )

    def answer(tokens, cache, limits=None) -> str:
        parts = stream_generate(
            model, tokenizer, tokens, MAX_TOKENS, prompt_cache=cache, logits_processors=limits
        )
        return "".join(p.text for p in parts)

    prompts = [encode(t) for t in texts]
    # 지시문은 모든 문장이 같다. 한 번만 계산하고 복사해서 쓴다
    shared = 0
    while len({tuple(p[: shared + 1]) for p in prompts}) == 1:
        shared += 1
    base = make_prompt_cache(model)
    model(mx.array(prompts[0][:shared])[None], cache=base)
    mx.eval([c.state for c in base])
    end = tokenizer.eos_token_id
    choices = [[*tokenizer.encode(n, add_special_tokens=False), end] for n in names]
    result = {"limited": [], "free": [], "exact": [], "seconds": []}
    for p in prompts:
        start = time.perf_counter()
        text = answer(p[shared:], copy.deepcopy(base), [only_labels(choices)])
        result["seconds"].append(time.perf_counter() - start)
        result["limited"].append(read_label(text, names)[0])
        guess, exact = read_label(answer(p[shared:], copy.deepcopy(base)), names)
        result["free"].append(guess)
        result["exact"].append(exact)
    return result


def summary(gold: list[str], got: dict) -> dict:
    return {
        "macro_f1": round(macro_f1(list(zip(gold, got["limited"], strict=True))), 4),
        "right": sum(g == a for g, a in zip(gold, got["limited"], strict=True)),
        "n": len(gold),
        "free_macro_f1": round(macro_f1(list(zip(gold, got["free"], strict=True))), 4),
        "label_only_rate": round(sum(got["exact"]) / len(gold), 4),
        "median_seconds": round(median(got["seconds"]), 3),
    }


def read(task: str, part: str) -> tuple[str, list[str], list[str]]:
    """(지시문, 문장들, 정답들)"""
    path = DATA / task / f"{part}.jsonl"
    system = json.loads(path.read_text(encoding="utf-8").splitlines()[0])["messages"][0]["content"]
    rows = load(path)
    return system, [t for t, _ in rows], [label for _, label in rows]


def load_model():
    from mlx_lm import load as load_llm

    repo, revision = MODELS["gemma-4-e4b"]
    return load_llm(repo, revision=revision)


def checkpoint(task: str, rate: str, epoch: int) -> Path:
    steps = len(load(DATA / task / "train.jsonl")) // BATCH
    return OUT / task / rate / f"{steps * epoch:07d}_adapters.safetensors"


def save(path: Path, report: dict) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("저장:", path)


def run_valid() -> None:
    from mlx_lm.tuner.utils import linear_to_lora_layers

    model, tokenizer = load_model()
    report: dict = {task: {} for task in TASKS}
    sets = {task: read(task, "valid") for task in TASKS}
    for task, (system, texts, gold) in sets.items():
        before = solve(model, tokenizer, system, texts, sorted(set(gold)))
        report[task]["before"] = summary(gold, before)
        print(task, "학습 전", report[task]["before"], flush=True)
    linear_to_lora_layers(model, LAYERS, LORA)
    for task, (system, texts, gold) in sets.items():
        tried = []
        for epoch in range(1, EPOCHS + 1):
            for rate in RATES:
                model.load_weights(str(checkpoint(task, rate, epoch)), strict=False)
                got = solve(model, tokenizer, system, texts, sorted(set(gold)))
                tried.append({"rate": rate, "epoch": epoch, **summary(gold, got)})
                print(task, tried[-1], flush=True)
        report[task]["tried"] = tried
        # max는 점수가 같으면 먼저 나온 것(바퀴 수가 적고 학습률이 낮은 것)을 고른다
        report[task]["chosen"] = max(tried, key=lambda x: x["macro_f1"])
    save(VALID, report)


def run_test() -> None:
    from mlx_lm.tuner.utils import linear_to_lora_layers

    if TEST.exists():
        raise SystemExit(f"{TEST}가 이미 있다. 시험 문장은 한 번만 채점한다.")
    chosen = {t: r["chosen"] for t, r in json.loads(VALID.read_text(encoding="utf-8")).items()}
    paths = {t: checkpoint(t, c["rate"], c["epoch"]) for t, c in chosen.items()}
    if missing := [str(p) for p in paths.values() if not p.exists()]:
        raise SystemExit(f"어댑터가 없다: {missing}")
    sets = {task: read(task, "test") for task in TASKS}
    model, tokenizer = load_model()
    got: dict = {task: {} for task in TASKS}
    for task, (system, texts, gold) in sets.items():
        got[task]["before"] = solve(model, tokenizer, system, texts, sorted(set(gold)))
    linear_to_lora_layers(model, LAYERS, LORA)
    for task, (system, texts, gold) in sets.items():
        model.load_weights(str(paths[task]), strict=False)
        got[task]["after"] = solve(model, tokenizer, system, texts, sorted(set(gold)))
    report = {}
    for task, (_, texts, gold) in sets.items():
        predict = centroid(load(DATA / task / "train.jsonl"))
        near = [predict(t) for t in texts]
        after = got[task]["after"]["limited"]
        report[task] = {
            "chosen": {k: chosen[task][k] for k in ("rate", "epoch")},
            "before": summary(gold, got[task]["before"]),
            "after": summary(gold, got[task]["after"]),
            "embedding": {
                "macro_f1": round(macro_f1(list(zip(gold, near, strict=True))), 4),
                "right": sum(g == a for g, a in zip(gold, near, strict=True)),
                "n": len(gold),
            },
        }
        for name, other in (("before", got[task]["before"]["limited"]), ("embedding", near)):
            low, high = difference_range(gold, after, other, macro_f1)
            report[task][f"after_minus_{name}"] = {
                "range95": [round(low, 4), round(high, 4)],
                "only_one_right": only_one_right(gold, after, other),
            }
        report[task]["answers"] = [
            {"gold": g, "before": b, "after": a, "embedding": e}
            for g, b, a, e in zip(gold, got[task]["before"]["limited"], after, near, strict=True)
        ]
        print(task, {k: v for k, v in report[task].items() if k != "answers"}, flush=True)
    save(TEST, report)


def run_router() -> None:
    """서비스의 라우터(규칙+임베딩)와 비교한다. 개수만 저장하고 문항은 보여 주지 않는다.

    scripts/eval_routing.py와 같은 문장, 같은 셈법이다. "거절"은 법령 검색으로 센다.
    """
    from eval_routing import EVAL, fold, rows
    from mlx_lm.tuner.utils import linear_to_lora_layers

    from compliance_assistant.routing.router import DECISION, LAW

    sets = {
        "law": [(r["question"], LAW) for r in rows(EVAL / "law_qa.jsonl")],
        "law_final": [(r["question"], LAW) for r in rows(EVAL / "law_qa_final.jsonl")],
        "decision": [(r["question"], DECISION) for r in rows(EVAL / "decision_qa.jsonl")],
        "model": [(r["text"], r["tool"]) for r in rows(EVAL / "routing.jsonl")],
    }
    system, _, gold = read("tool_choice", "valid")
    names = sorted(set(gold))
    chosen = json.loads(VALID.read_text(encoding="utf-8"))["tool_choice"]["chosen"]
    model, tokenizer = load_model()
    report: dict = {name: {"n": len(items)} for name, items in sets.items()}
    texts = [t for items in sets.values() for t, _ in items]
    answers = [(name, a) for name, items in sets.items() for _, a in items]
    for when in ("before", "after"):
        if when == "after":
            linear_to_lora_layers(model, LAYERS, LORA)
            path = checkpoint("tool_choice", chosen["rate"], chosen["epoch"])
            model.load_weights(str(path), strict=False)
        guesses = solve(model, tokenizer, system, texts, names)["limited"]
        for name in sets:
            report[name][when] = sum(
                fold(g) == a for (n, a), g in zip(answers, guesses, strict=True) if n == name
            )
    print(json.dumps(report, ensure_ascii=False))
    save(ROUTER, report)


def main() -> None:
    ap = argparse.ArgumentParser(description="LoRA 전후 비교 (이슈 #50)")
    ap.add_argument("part", choices=["valid", "test", "router"])
    {"valid": run_valid, "test": run_test, "router": run_router}[ap.parse_args().part]()


if __name__ == "__main__":
    main()
