"""두 방법의 비교 지표가 약속대로 동작하는지 확인한다."""

import pytest

from compliance_assistant.training.compare import difference_range, only_one_right


def accuracy(pairs):
    return sum(g == p for g, p in pairs) / len(pairs)


GOLD = ["a", "b"] * 50


def test_same_answers_have_no_difference():
    assert difference_range(GOLD, GOLD, GOLD, accuracy, rounds=100) == (0, 0)


def test_clear_winner_stays_above_zero_and_order_matters():
    bad = ["a"] * 100
    low, high = difference_range(GOLD, GOLD, bad, accuracy, rounds=200)
    assert 0 < low <= 0.5 <= high
    low, high = difference_range(GOLD, bad, GOLD, accuracy, rounds=200)
    assert high < 0


def test_tiny_gap_includes_zero():
    """100문장에서 한 문장 차이는 우연일 수 있다."""
    almost = ["b", *GOLD[1:]]
    low, _ = difference_range(GOLD, GOLD, almost, accuracy, rounds=500)
    assert low == 0


def test_only_one_right():
    assert only_one_right(["a", "a", "a", "a"], ["a", "a", "b", "b"], ["a", "b", "a", "b"]) == (
        1,
        1,
    )


def test_rejects_different_lengths():
    with pytest.raises(ValueError, match="개수"):
        difference_range(["a"], ["a"], [], accuracy)
