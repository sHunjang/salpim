"""분류 과제 하나를 LoRA로 학습하는 스크립트 (이슈 #50, 맥 전용).

실행 (먼저 uv run scripts/build_training_data.py, 한 번에 하나만):
    uv run --group train scripts/train_lora.py clause_type 1e-5
    uv run --group train scripts/train_lora.py --all          # 정해 둔 후보를 차례로 모두

순서:
    1) 학습 문장을 "답할 때와 똑같은 모양"의 토큰으로 바꾼다
    2) 뒤쪽 16개 층에 작은 LoRA 층을 붙이고, 그 층만 학습한다
    3) 한 바퀴(모든 문장을 한 번씩)마다 training/lora/adapters/에 저장한다 (gitignore 대상)
    4) 어느 것을 쓸지는 scripts/eval_lora.py가 검증 문장으로 정한다. 시험 문장은 열지 않는다

왜 mlx_lm.lora 명령을 그대로 쓰지 않는가:
    그 명령은 이 모델의 입력 앞에 "생각하고 답하기" 표시(<|think|>)를 넣는다. 우리는 그 표시
    없이 답하게 하므로, 그대로 쓰면 학습할 때와 쓸 때의 입력이 달라진다.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from benchmark_llm import GIB, MODELS

DATA = Path("data/processed/training")
OUT = Path("training/lora/adapters")
TASKS = ("clause_type", "tool_choice")
RATES = ("1e-5", "5e-5")  # 시험해 볼 학습률. 시작하기 전에 정했고 결과를 보고 늘리지 않는다
EPOCHS = 2
BATCH = 4
LAYERS = 16
LORA = {"rank": 8, "dropout": 0.0, "scale": 20.0}  # mlx-lm 기본값
SEED = 50


def to_tokens(tokenizer, messages: list[dict]) -> tuple[list[int], int]:
    """(질문+답 토큰, 답이 시작하는 자리). 답 앞쪽은 학습 점수에 넣지 않는다.

    점수에 넣으면 모델이 처리방침 문장을 따라 쓰는 연습에 힘을 쓴다. 배울 것은 라벨뿐이다.
    """
    question = tokenizer.apply_chat_template(
        messages[:-1], add_generation_prompt=True, enable_thinking=False
    )
    # <turn|>는 이 모델이 "내 말은 끝"이라고 알리는 표시다. 함께 배워야 라벨만 쓰고 멈춘다
    answer = tokenizer.encode(messages[-1]["content"] + "<turn|>", add_special_tokens=False)
    return list(question) + list(answer), len(question)


def train_one(task: str, rate: str) -> None:
    import mlx.core as mx
    import mlx.optimizers as optim
    import numpy as np
    from mlx_lm import load
    from mlx_lm.tuner.trainer import TrainingArgs, train
    from mlx_lm.tuner.utils import linear_to_lora_layers

    mx.random.seed(SEED)
    np.random.seed(SEED)  # mlx-lm이 문장을 섞을 때 쓴다
    repo, revision = MODELS["gemma-4-e4b"]
    model, tokenizer = load(repo, revision=revision)
    lines = (DATA / task / "train.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [to_tokens(tokenizer, json.loads(line)["messages"]) for line in lines]
    model.freeze()
    linear_to_lora_layers(model, LAYERS, LORA)

    folder = OUT / task / rate
    folder.mkdir(parents=True, exist_ok=True)
    steps = len(rows) // BATCH  # 한 바퀴. 4개가 안 되게 남는 문장은 mlx-lm이 뺀다
    config = {
        "fine_tune_type": "lora",
        "num_layers": LAYERS,
        "lora_parameters": LORA,
        "model": repo,
        "revision": revision,
        "learning_rate": float(rate),
        "batch_size": BATCH,
        "steps_per_epoch": steps,
        "seed": SEED,
    }
    start = time.perf_counter()
    train(
        model,
        optim.Adam(learning_rate=float(rate)),
        rows,
        args=TrainingArgs(
            batch_size=BATCH,
            iters=steps * EPOCHS,
            steps_per_report=20,
            steps_per_save=steps,
            adapter_file=folder / "adapters.safetensors",
            grad_checkpoint=True,  # 메모리를 약 11에서 6 GiB대로 줄인다 (#19에서 측정)
        ),
    )
    config["train_seconds"] = round(time.perf_counter() - start)
    config["peak_gib"] = round(mx.get_peak_memory() / GIB, 2)
    (folder / "adapter_config.json").write_text(json.dumps(config, indent=1), encoding="utf-8")
    print(f"끝: {task} {rate} {config['train_seconds']}초, {config['peak_gib']} GiB", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="LoRA 학습 (이슈 #50)")
    ap.add_argument("task", nargs="?", choices=TASKS)
    ap.add_argument("rate", nargs="?", choices=RATES)
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    if args.all:
        # 하나씩 새 프로세스로 돌려 앞 학습이 쓴 메모리를 확실히 돌려준다
        for task in TASKS:
            for rate in RATES:
                subprocess.run([sys.executable, __file__, task, rate], check=True)
    elif args.task and args.rate:
        train_one(args.task, args.rate)
    else:
        ap.error("과제와 학습률을 적거나 --all을 쓴다")


if __name__ == "__main__":
    main()
