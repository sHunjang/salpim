"""compare_answers.py의 집계 테스트. 섞인 순서를 되돌려 제 모델에 점수를 주는지 본다."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# scripts는 패키지가 아니라서 폴더를 직접 알려 준다
sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
from compare_answers import tally  # noqa: E402

KEY = {"q1": {"A": "m1", "B": "m2"}, "q2": {"A": "m2", "B": "m1"}}


def test_tally_follows_key_not_letter():
    """q1의 A와 q2의 B가 같은 모델이다. 글자가 아니라 열쇠를 따라야 한다."""
    result = tally(KEY, {"q1": {"A": "GS", "B": ""}, "q2": {"A": "X", "B": "G"}})
    assert result["m1"]["문장"] == 2
    assert result["m1"]["문장·내용·인용 오류 없음"] == 0
    # 조문 번호를 안 적은 것은 틀린 것과 따로 센다
    assert result["m2"]["조문 번호 없음"] == 1
    assert result["m2"]["문장·내용·인용 오류 없음"] == 2


@pytest.mark.parametrize(
    "grades",
    [
        {"q1": {"A": "", "B": ""}},  # q2 채점이 없다
        {"q1": {"A": ""}, "q2": {"A": "", "B": ""}},  # B 채점이 없다
        {"q1": {"A": "Z", "B": ""}, "q2": {"A": "", "B": ""}},  # 모르는 기호
    ],
)
def test_tally_rejects_incomplete_grades(grades):
    with pytest.raises(ValueError):
        tally(KEY, grades)
