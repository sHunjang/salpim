"""학습 데이터가 너무 쉽지 않은지, 파인튜닝 없는 단순한 방법으로 먼저 풀어 보는 스크립트.

한 줄 요약:
    train으로 단순 분류기를 만들어 valid와 test를 따로 풀고, 정확도와 매크로 F1을 보여 준다.
    틀린 문장은 valid만 보여 준다. test를 보고 고치면 마지막 점수를 믿을 수 없기 때문이다.

실행 방법 (먼저 uv run scripts/build_training_data.py):
    uv run scripts/baseline_training_data.py                # 글자 조각만 쓰는 방법
    uv run scripts/baseline_training_data.py --embedding    # 임베딩 모델을 쓰는 방법도 함께

왜 필요한가:
    단순한 방법으로도 거의 다 맞힌다면 LoRA를 쓸 이유가 없거나, 데이터에 뻔한 단서가 있다는 뜻이다.
    나중에 LoRA 모델은 적어도 이 점수를 넘어야 한다.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

from compliance_assistant.training.dataset import pieces

Pair = tuple[str, str]  # (문장, 라벨)


def load(path: Path) -> list[Pair]:
    rows = [json.loads(line)["messages"] for line in path.read_text(encoding="utf-8").splitlines()]
    return [(m[1]["content"], m[2]["content"]) for m in rows]


def naive_bayes(train: list[Pair]) -> Callable[[str], str]:
    """라벨마다 자주 나오는 두 글자 조각을 세어, 가장 그럴듯한 라벨을 고른다."""
    seen: dict[str, Counter] = defaultdict(Counter)
    for text, label in train:
        seen[label].update(pieces(text))
    size = len({p for c in seen.values() for p in c})

    def predict(text: str) -> str:
        def score(label: str) -> float:
            c = seen[label]
            total = sum(c.values()) + size
            # +1: 처음 보는 조각이 있어도 확률이 0이 되지 않게 한다
            return sum(math.log((c[p] + 1) / total) for p in pieces(text))

        return max(sorted(seen), key=score)

    return predict


def centroid(train: list[Pair]) -> Callable[[str], str]:
    """라벨마다 벡터의 평균(중심)을 구하고, 새 문장과 가장 가까운 중심의 라벨을 고른다."""
    from compliance_assistant.rag.retrieval import DEFAULT_MODEL, EMBEDDING_MODELS, Embedder

    embedder = Embedder(EMBEDDING_MODELS[DEFAULT_MODEL])
    vectors = embedder.encode_queries([t for t, _ in train])
    groups: dict[str, list] = defaultdict(list)
    for (_, label), vector in zip(train, vectors, strict=True):
        groups[label].append(vector)
    centers = {k: [sum(x) / len(v) for x in zip(*v, strict=True)] for k, v in groups.items()}

    def predict(text: str) -> str:
        v = embedder.encode_queries([text])[0]

        def cosine(label: str) -> float:
            c = centers[label]
            return sum(a * b for a, b in zip(v, c, strict=True)) / math.hypot(*c)

        return max(sorted(centers), key=cosine)

    return predict


def macro_f1(pairs: list[tuple[str, str]]) -> float:
    """라벨마다 F1을 구해 평균한다. (정답, 예측) 목록을 받는다."""
    scores = []
    for label in {t for t, _ in pairs}:
        hit = sum(t == p == label for t, p in pairs)
        scores.append(
            2 * hit / (sum(t == label for t, _ in pairs) + sum(p == label for _, p in pairs))
        )
    return sum(scores) / len(scores)


def main() -> None:
    ap = argparse.ArgumentParser(description="학습 데이터 난이도 확인")
    ap.add_argument("--data", type=Path, default=Path("data/processed/training"))
    ap.add_argument("--embedding", action="store_true")
    args = ap.parse_args()
    methods = {"글자 조각": naive_bayes} | ({"임베딩 중심": centroid} if args.embedding else {})
    for folder in sorted(p for p in args.data.iterdir() if p.is_dir()):
        train = load(folder / "train.jsonl")
        for name, build in methods.items():
            predict = build(train)
            for part in ("valid", "test"):
                held = load(folder / f"{part}.jsonl")
                pairs = [(label, predict(text)) for text, label in held]
                right = sum(t == p for t, p in pairs)
                print(f"[{folder.name}] {name} {part}: 정확도 {right}/{len(held)}", end="")
                print(f" = {right / len(held):.3f}, 매크로 F1 {macro_f1(pairs):.3f}")
                for (text, _), (t, p) in zip(held, pairs, strict=True):
                    if part == "valid" and t != p:
                        print(f"    정답 {t} / 예측 {p}: {text}")


if __name__ == "__main__":
    main()
