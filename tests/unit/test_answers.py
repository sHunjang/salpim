"""answers.py 테스트. 모델 없이 답 글자만으로 확인한다."""

from __future__ import annotations

import pytest

from compliance_assistant.training.answers import INVALID, read_label

LABELS = ["retention", "third_party", "other"]


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("retention", ("retention", True)),
        (" third_party\n", ("third_party", True)),  # 앞뒤 공백은 봐준다
        ("정답은 retention입니다.", ("retention", False)),  # 뜻은 맞지만 형식을 어겼다
        ("**Other**", ("other", False)),
        ("retention, other", (INVALID, False)),  # 두 개를 답하면 고르지 않은 것이다
        ("보유 기간", (INVALID, False)),
        ("another", (INVALID, False)),  # 다른 단어의 일부는 라벨이 아니다
        ("", (INVALID, False)),
    ],
)
def test_read_label(answer, expected):
    assert read_label(answer, LABELS) == expected
