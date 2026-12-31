"""학습 데이터의 검사와 분할이 약속대로 동작하는지 확인한다."""

from collections import Counter
from pathlib import Path

import pytest

from compliance_assistant.training.dataset import (
    SAME_GROUP,
    Example,
    clean_text,
    find_problems,
    parse_source,
    private_hits,
    similarity,
    split,
    to_chat,
)

RATIOS = {"train": 0.7, "valid": 0.15, "test": 0.15}


def ex(i: int, text: str, label: str = "a", hard: bool = False) -> Example:
    return Example(f"t-{i:03d}", text, label, hard)


def words(i: int) -> str:
    """서로 겹치지 않는 글자로 된 가짜 문장. i가 다르면 글자도 모두 다르다."""
    return "".join(chr(0xAC00 + i * 10 + k) for k in range(8))


def test_parse_source_reads_label_and_hard_mark():
    got = parse_source("[a]\n쉬운  문장\n\n[b]\n*어려운 문장\n", "x")
    assert [(e.id, e.text, e.label, e.hard) for e in got] == [
        ("x-001", "쉬운 문장", "a", False),
        ("x-002", "어려운 문장", "b", True),
    ]


def test_parse_source_rejects_text_before_label():
    with pytest.raises(ValueError, match="1번째 줄"):
        parse_source("라벨 없는 문장", "x")


def test_clean_text_unifies_korean_letters():
    assert clean_text("\u1100\u1161  나") == "가 나"  # ㄱ+ㅏ를 "가" 한 글자로


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("문의 02-123-4567", ["전화번호"]),
        ("문의 02-000-0000", []),  # 0으로 채운 가짜 번호
        ("a@b.co.kr로 보내세요", ["이메일"]),
        ("help@example.com으로 보내세요", []),
        ("주식회사 가나다", ["회사 이름"]),
    ],
)
def test_private_hits(text, expected):
    assert private_hits(text) == expected


def test_find_problems_reports_everything_at_once():
    items = [ex(1, words(1)), ex(2, words(1)), ex(3, "짧다", "b"), ex(4, words(4), "z")]
    problems = find_problems(items, ["a", "b"], per_label=1, eval_questions=[words(4)])
    text = "\n".join(problems)
    for expected in ("a: 2개", "거의 같은 문장", "길이 2자", "모르는 라벨: z", "평가셋"):
        assert expected in text


def test_find_problems_passes_clean_data():
    items = [ex(1, words(1)), ex(2, words(2), "b")]
    assert find_problems(items, ["a", "b"], per_label=1) == []


def test_split_keeps_ratio_per_label_and_every_example():
    items = [ex(i, words(i), "ab"[i % 2], i % 10 < 2) for i in range(40)]
    parts = split(items, RATIOS)
    assert sorted(e.id for p in parts.values() for e in p) == [e.id for e in items]
    assert Counter(e.label for e in parts["test"]) == {"a": 3, "b": 3}
    assert {e.hard for e in parts["test"]} == {True, False}


def test_split_never_separates_similar_sentences():
    # 다섯 문장씩 거의 같은 여섯 무리
    items = [ex(i, words(i // 5) + chr(0xC000 + i), "a") for i in range(30)]
    parts = split(items, RATIOS)
    for one in parts:
        for other in parts:
            if one != other:
                pairs = [similarity(a.text, b.text) for a in parts[one] for b in parts[other]]
                assert max(pairs) < SAME_GROUP


def test_split_is_repeatable():
    items = [ex(i, words(i)) for i in range(20)]
    assert split(items, RATIOS) == split(items, RATIOS)


def test_to_chat_answers_with_label_only():
    messages = to_chat(ex(1, "문장", "purpose"), "설명")["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant"]
    assert messages[-1]["content"] == "purpose"


@pytest.mark.parametrize("name", ["clause_type", "tool_choice"])
def test_training_sentences_do_not_repeat_the_test_sentences(name):
    """학습 문장이 시험 문장과 비슷하면, 외운 것을 실력으로 착각한다."""
    train, test = (
        parse_source(Path(folder, f"{name}.txt").read_text(encoding="utf-8"), "x")
        for folder in ("training/synth", "eval/dataset")
    )
    close = [a.text for a in train if any(similarity(a.text, b.text) >= SAME_GROUP for b in test)]
    assert close == []
