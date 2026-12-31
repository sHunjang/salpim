"""두 방법의 점수 차이가 우연인지 가늠한다.

한 줄 요약:
    같은 문장을 푼 두 방법의 점수 차이를, 문장을 바꿔 뽑아 가며 여러 번 다시 재서 범위로 보여 준다.

왜 필요한가:
    시험 문장이 150~260개뿐이라 몇 문장만 달라져도 점수가 움직인다. 범위가 0을 포함하면
    "더 낫다"고 말하지 않는다.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence

Pairs = list[tuple[str, str]]  # (정답, 예측)


def difference_range(
    gold: Sequence[str],
    ours: Sequence[str],
    other: Sequence[str],
    score: Callable[[Pairs], float],
    rounds: int = 2000,
    seed: int = 50,
) -> tuple[float, float]:
    """ours의 점수 - other의 점수의 95% 범위 (짝지은 부트스트랩).

    문장 번호를 겹쳐도 되게 무작위로 뽑는다. 두 방법에 같은 번호를 써야 "어려운 문장이 많이
    뽑힌 탓"이 양쪽에 똑같이 들어가 상쇄된다.
    """
    if not gold or not len(gold) == len(ours) == len(other):
        raise ValueError("정답과 두 답의 개수가 같고 1개 이상이어야 합니다")
    rng = random.Random(seed)
    gaps = []
    for _ in range(rounds):
        picked = rng.choices(range(len(gold)), k=len(gold))
        a = score([(gold[i], ours[i]) for i in picked])
        b = score([(gold[i], other[i]) for i in picked])
        gaps.append(a - b)
    gaps.sort()
    return gaps[int(rounds * 0.025)], gaps[int(rounds * 0.975) - 1]


def only_one_right(
    gold: Sequence[str], ours: Sequence[str], other: Sequence[str]
) -> tuple[int, int]:
    """(ours만 맞힌 수, other만 맞힌 수). 둘 다 맞히거나 틀린 문장은 비교에 도움이 안 된다."""
    rows = list(zip(gold, ours, other, strict=True))
    return sum(g == a != b for g, a, b in rows), sum(g == b != a for g, a, b in rows)
