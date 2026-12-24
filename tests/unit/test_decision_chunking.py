"""결정문 자르기 테스트. 글은 모두 지어낸 것이다."""

from datetime import date

import pytest

from compliance_assistant.ingest.decision_mask import Masked
from compliance_assistant.rag.decision_chunking import build_decision_chunks, split_long

REASON = (
    "Ⅰ. 기초 사실피심인은 학교이다. Ⅱ. 사실조사 결과파일이 게시되었다. "
    "Ⅲ. 위법성 판단안전조치를 하지 않았다. Ⅳ. 처분 및 결정과태료를 부과한다."
)


def test_splits_by_heading_and_labels_kind():
    chunks = build_decision_chunks(
        "7", Masked({"주문": "과태료를 부과한다.", "이유": REASON}), date(2026, 4, 8)
    )
    assert [c.kind for c in chunks] == ["주문", "사실", "사실", "판단", "처분"]
    assert chunks[0].chunk_id == "ppc:7:1"
    assert {c.decided_on for c in chunks} == {"2026-04-08"}


def test_undated_decision_is_kept():
    chunks = build_decision_chunks("7", Masked({"이유": REASON}), None)
    assert chunks and chunks[0].decided_on is None


def test_refuses_text_that_may_contain_names():
    with pytest.raises(ValueError):
        build_decision_chunks("7", Masked({"이유": REASON}, doubts=["모르는 별칭 1종"]), None)


@pytest.mark.parametrize("text", ["가나다라마바사.다. " * 40, "가" * 500])
def test_split_long_respects_limit_and_loses_nothing(text):
    pieces = split_long(text, 100)
    assert max(map(len, pieces)) <= 100
    assert "".join("".join(pieces).split()) == "".join(text.split())


def test_empty_text_makes_no_chunk():
    assert build_decision_chunks("7", Masked({}), None) == []
