"""검색 결과를 채점한다.

한 줄 요약:
    검색기가 찾은 조문 순위와 정답 조문을 비교해 Recall@k와 MRR을 계산한다.

두 점수의 뜻:
    Recall@k : 정답 조문 중 상위 k개 안에 들어온 비율. "근거를 빠뜨리지 않았나"
    MRR      : 첫 정답이 몇 등인지의 역수. 1등이면 1, 2등이면 0.5. "얼마나 위에 있나"

왜 Recall이 중심인가:
    RAG에서 LLM은 검색된 조문만 보고 답한다. 정답 조문이 빠지면 LLM이 좋아도 맞힐 수 없다.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Sequence


def unique_in_order[T: Hashable](items: Iterable[T]) -> list[T]:
    """겹치는 것을 빼고 먼저 나온 순서를 지킨다.

    한 조문이 여러 조각(#1, #2)으로 나뉘어 있으면 같은 조문이 순위에 여러 번 나온다.
    가장 높은 순위 하나만 남겨야 "조문 k개"를 공평하게 셀 수 있다.
    """
    return list(dict.fromkeys(items))


def recall_at_k(ranked: Sequence[Hashable], answers: Iterable[Hashable], k: int) -> float:
    """정답 중 상위 k개 안에 있는 비율. 정답이 2개인데 1개만 찾았으면 0.5."""
    wanted = set(answers)
    if not wanted:
        raise ValueError("정답이 없는 문항은 Recall을 계산할 수 없습니다 (범위 밖 문항)")
    if k < 1:
        raise ValueError("k는 1 이상이어야 합니다")
    return len(wanted & set(ranked[:k])) / len(wanted)


def reciprocal_rank(ranked: Sequence[Hashable], answers: Iterable[Hashable]) -> float:
    """첫 정답 순위의 역수. 정답이 하나도 없으면 0."""
    wanted = set(answers)
    return next((1 / rank for rank, x in enumerate(ranked, start=1) if x in wanted), 0.0)
