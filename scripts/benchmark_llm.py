"""로컬 LLM 후보를 같은 문제로 재는 스크립트 (이슈 #19).

한 줄 요약:
    학습·검증 문장을 모델에게 풀게 하고, 매크로 F1, 라벨 준수율, 속도, 최대 메모리를 기록한다.

실행 방법 (먼저 uv run scripts/build_training_data.py, 맥 전용):
    uv run --group train scripts/benchmark_llm.py qwen3.5-4b
    uv run --group train scripts/benchmark_llm.py embedding    # LLM 없이 푸는 비교 기준

처리 순서:
    1) 모델을 불러온다. 버전(커밋 해시)을 고정해서 나중에도 같은 파일로 잰다
    2) 과제마다 공통 지시문을 한 번만 계산해 두고, 문장마다 그 복사본에 이어서 푼다
    3) 같은 문장을 "라벨 이름만 쓸 수 있게" 제한하고 한 번 더 푼다 (constrained)
       자유롭게 답한 점수와 비교하면 뜻을 몰라 틀렸는지, 형식을 못 지켜 틀렸는지 나눌 수 있다
    4) 몇 문장은 지시문까지 처음부터 다시 풀어, 답이 같은지와 재사용 없는 속도를 잰다
    5) 채점해서 eval/reports에 저장한다

규칙:
    - 시험(test) 묶음은 열지 않는다. 모델을 고르는 데 쓰면 마지막 시험 점수를 믿을 수 없다
    - 한 번에 한 모델만 돌린다. 함께 돌리면 GPU를 나눠 써서 속도와 메모리 값이 틀어진다
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import time
from collections import Counter
from datetime import date
from importlib.metadata import version
from pathlib import Path
from statistics import mean, median

from baseline_training_data import load, macro_f1

from compliance_assistant.training.answers import read_label

# 별명 → (Hugging Face 저장소, 커밋 해시). 해시를 고정해야 저장소가 바뀌어도 같은 모델이다
MODELS = {
    "qwen3.5-4b": (
        "mlx-community/Qwen3.5-4B-MLX-4bit",
        "32f3e8ecf65426fc3306969496342d504bfa13f3",
    ),
    "kanana-2-3b": (
        "mlx-community/kanana-2-3b-instruct-4bit",
        "28ccaa872d4e592188b190fe89b2afe05b53f02d",
    ),
    "gemma-4-e4b": (
        "mlx-community/gemma-4-e4b-it-4bit",
        "475b9088d29754a3379866cf5aeb6b41acd313c2",
    ),
    # 아래 둘은 답변 비교에만 썼다. 개인이 4bit로 변환한 파일이다
    "ax-4.0-light": (
        "meetLog/A.X-4.0-Light-mlx-4bit",
        "3f1bca82c1da1d4467fdc3829a5374129ea2af4e",
    ),
    "kanana-1.5-8b": (
        "KYUNGYONG/kanana-1.5-8b-instruct-2505-mlx-4Bit",
        "a2312b7b40d46cdec7237c31d56c8d0d4d858bc0",
    ),
}
USED_SPLITS = ("train", "valid")  # test는 일부러 뺐다
MAX_TOKENS = 24  # 라벨은 몇 토큰이면 끝난다. 길게 설명하는 답은 여기서 끊는다
RECHECK = 5  # 과제마다 지시문 재사용 없이 다시 풀어 볼 문장 수
FOLDS = 5
GIB = 1024**3


def only_labels(choices: list[list[int]]):
    """라벨을 이루는 토큰만 고를 수 있게 막는 함수를 만든다 (문장마다 새로 만들어 쓴다).

    예) 지금까지 "third"를 썼다면 다음에 올 수 있는 것은 "_party"뿐이다. 나머지 토큰의 점수는
    마이너스 무한대로 바꿔 절대 뽑히지 않게 한다. choices는 끝 표시까지 붙인 라벨별 토큰 목록이다.
    """
    import mlx.core as mx

    start = None

    def limit(tokens, logits):
        nonlocal start
        if start is None:  # 첫 호출 때까지의 토큰은 질문이다. 그 뒤가 모델이 쓴 답이다
            start = len(tokens)
        written = tokens[start:].tolist()
        n = len(written)
        allowed = sorted({c[n] for c in choices if len(c) > n and c[:n] == written})
        masked = mx.full(logits.shape, -mx.inf, dtype=logits.dtype)
        if allowed:
            masked[..., mx.array(allowed)] = logits[..., mx.array(allowed)]
            return masked
        return logits  # 라벨을 이미 다 썼다. 이 뒤의 토큰은 버려진다

    return limit


def run_llm(name: str, tasks: dict) -> tuple[dict, dict]:
    """모델로 모든 문장을 풀고 (과제별 답 목록, 모델 정보)를 돌려준다."""
    import mlx.core as mx
    from mlx_lm import load as load_model
    from mlx_lm import stream_generate
    from mlx_lm.models.cache import make_prompt_cache

    repo, revision = MODELS[name]
    started = time.perf_counter()
    model, tokenizer = load_model(repo, revision=revision)
    info = {
        "repo": repo,
        "revision": revision,
        "load_seconds": round(time.perf_counter() - started, 1),
        "weights_gib": round(mx.get_active_memory() / GIB, 2),
    }

    def encode(system: str, text: str) -> list[int]:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": text}]
        # enable_thinking=False: 긴 생각 과정 없이 바로 답하게 한다. 세 모델의 조건을 맞춘다
        return tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, enable_thinking=False
        )

    def answer(tokens: list[int], cache, limits=None) -> tuple[str, float]:
        """답과 걸린 시간(초). 늘 가장 확률이 높은 토큰을 골라서 다시 재도 답이 같다."""
        t0 = time.perf_counter()
        parts = stream_generate(
            model,
            tokenizer,
            tokens,
            max_tokens=MAX_TOKENS,
            prompt_cache=cache,
            logits_processors=limits,
        )
        text = "".join(part.text for part in parts)
        return text, time.perf_counter() - t0

    outputs, cold, mismatches = {}, [], 0
    for task, (system, rows) in tasks.items():
        prompts = [encode(system, text) for _, text, _ in rows]
        # 모든 프롬프트에서 똑같은 앞부분의 길이. 마지막 토큰은 남겨야 이어서 풀 수 있다
        shared = 0
        while len({tuple(p[: shared + 1]) for p in prompts}) == 1:
            shared += 1
        base = make_prompt_cache(model)
        model(mx.array(prompts[0][:shared])[None], cache=base)
        mx.eval([c.state for c in base])  # MLX는 계산을 미루므로 여기서 실제로 끝내게 한다

        answer(prompts[0], make_prompt_cache(model))  # 준비 운동. 첫 실행은 느려서 재지 않는다
        # 복사본을 쓴다. 원본에 이어 쓰면 앞 문장의 내용이 다음 문장에 섞인다
        outputs[task] = [answer(p[shared:], copy.deepcopy(base)) for p in prompts]
        names = sorted({label for _, _, label in rows})
        end = tokenizer.eos_token_id
        choices = [[*tokenizer.encode(n, add_special_tokens=False), end] for n in names]
        outputs[f"{task}/constrained"] = [
            answer(p[shared:], copy.deepcopy(base), [only_labels(choices)]) for p in prompts
        ]
        for i in range(0, len(prompts), max(1, len(prompts) // RECHECK)):
            text, seconds = answer(prompts[i], make_prompt_cache(model))
            cold.append(seconds)
            mismatches += text != outputs[task][i][0]
        info[f"prompt_tokens_{task}"] = round(mean(map(len, prompts)))
    info |= {
        "peak_memory_gib": round(mx.get_peak_memory() / GIB, 2),
        "median_seconds_no_reuse": round(median(cold), 3),
        "recheck": f"{len(cold)}문장 중 {mismatches}문장이 재사용 때와 다름",
        "mlx_lm": version("mlx-lm"),
        "mlx": version("mlx"),
    }
    return outputs, info


def run_embedding(tasks: dict) -> tuple[dict, dict]:
    """비교 기준: 라벨별 벡터 평균과 가장 가까운 라벨을 고른다.

    이 방법은 정답이 달린 문장이 있어야 하므로 5묶음으로 나눠, 4묶음으로 배우고 1묶음을 푼다.
    LLM은 예시를 하나도 보지 않으므로 이 비교는 임베딩 쪽에 유리하다.
    """
    import numpy as np

    from compliance_assistant.rag.retrieval import DEFAULT_MODEL, EMBEDDING_MODELS, Embedder

    embedder = Embedder(EMBEDDING_MODELS[DEFAULT_MODEL])
    outputs = {}
    for task, (_, rows) in tasks.items():
        t0 = time.perf_counter()
        vectors = np.array(embedder.encode_queries([text for _, text, _ in rows]))
        seconds = (time.perf_counter() - t0) / len(rows)
        # 라벨마다 순서대로 0,1,2,3,4번 묶음에 넣어 라벨 비율을 맞춘다
        seen: Counter = Counter()
        fold = []
        for _, _, label in rows:
            fold.append(seen[label] % FOLDS)
            seen[label] += 1
        fold, gold = np.array(fold), np.array([label for _, _, label in rows])
        names = sorted(seen)
        guesses = [""] * len(rows)
        for k in range(FOLDS):
            centers = np.array([vectors[(fold != k) & (gold == n)].mean(axis=0) for n in names])
            centers /= np.linalg.norm(centers, axis=1, keepdims=True)
            for i in np.flatnonzero(fold == k):
                guesses[i] = names[int((centers @ vectors[i]).argmax())]
        outputs[task] = [(g, seconds) for g in guesses]
    return outputs, {"repo": DEFAULT_MODEL, "method": f"라벨 중심과 비교, {FOLDS}묶음 교차 검증"}


def main() -> None:
    ap = argparse.ArgumentParser(description="로컬 LLM 후보 측정 (이슈 #19)")
    ap.add_argument("model", choices=[*MODELS, "embedding"])
    ap.add_argument("--data", type=Path, default=Path("data/processed/training"))
    ap.add_argument("--out", type=Path, default=Path("eval/reports"))
    args = ap.parse_args()

    tasks, digest = {}, hashlib.sha256()
    for folder in sorted(p for p in args.data.iterdir() if p.is_dir()):
        rows = []
        for split in USED_SPLITS:
            path = folder / f"{split}.jsonl"
            digest.update(path.read_bytes())
            rows += [(f"{split}-{i}", text, label) for i, (text, label) in enumerate(load(path))]
        first = json.loads((folder / "train.jsonl").read_text(encoding="utf-8").splitlines()[0])
        tasks[folder.name] = (first["messages"][0]["content"], rows)

    is_llm = args.model in MODELS
    outputs, info = run_llm(args.model, tasks) if is_llm else run_embedding(tasks)
    report = {"model": args.model, "date": date.today().isoformat(), **info}
    report |= {"data_sha256": digest.hexdigest(), "splits": USED_SPLITS, "tasks": {}}
    print(json.dumps(info, ensure_ascii=False))
    for task, (_, rows) in tasks.items():
        labels = {label for _, _, label in rows}
        items = []
        for (key, _, gold), (text, _) in zip(rows, outputs[task], strict=True):
            guess, exact = read_label(text, labels)
            items.append({"id": key, "gold": gold, "guess": guess, "exact": exact, "raw": text})
        pairs = [(x["gold"], x["guess"]) for x in items]
        summary = {
            "n": len(items),
            "macro_f1": round(macro_f1(pairs), 4),
            "accuracy": round(mean(g == p for g, p in pairs), 4),
            "label_only_rate": round(mean(x["exact"] for x in items), 4),
            "median_seconds": round(median(s for _, s in outputs[task]), 3),
        }
        if limited := outputs.get(f"{task}/constrained"):
            for x, (text, _) in zip(items, limited, strict=True):
                x["constrained"] = read_label(text, labels)[0]
            summary["macro_f1_constrained"] = round(
                macro_f1([(x["gold"], x["constrained"]) for x in items]), 4
            )
        report["tasks"][task] = {"summary": summary, "items": items}
        print(task, json.dumps(summary, ensure_ascii=False))
        wrong = Counter((g, p) for g, p in pairs if g != p)
        print("  자주 틀린 짝(정답→답):", [f"{g}→{p} {n}" for (g, p), n in wrong.most_common(6)])
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{report['date']}-llm-{args.model}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
