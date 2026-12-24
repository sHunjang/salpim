"""결정문 표본 고르기 테스트. 인터넷을 쓰지 않고, 글은 모두 지어낸 것이다."""

from datetime import date

import pytest

from compliance_assistant.ingest.decision_collect import (
    PAGE_SIZE,
    decision_id,
    fetch_all_lists,
    parse_date,
    pick_sample,
)


def item(number: int, day: str) -> dict:
    return {"결정문일련번호": str(number), "의결일": day}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2024.7.24.", date(2024, 7, 24)),
        ("2026. 11. 25", date(2026, 11, 25)),
        ("", None),
        (None, None),
        ("2024.13.1.", None),
    ],
)
def test_parse_date(text, expected):
    assert parse_date(text) == expected


def test_sample_takes_turns_by_year_and_includes_undated():
    items = [item(1, "2023.1.1."), item(2, "2023.2.1."), item(3, "2026.9.9."), item(4, "")]
    assert [decision_id(x) for x in pick_sample(items, 4)] == ["3", "1", "4", "2"]


def test_sample_respects_limit_and_short_lists():
    items = [item(1, "2023.1.1."), item(2, "2024.1.1.")]
    assert len(pick_sample(items, 1)) == 1
    assert len(pick_sample(items, 10)) == 2
    assert pick_sample([], 5) == []


def test_decision_id_rejects_unsafe_names():
    with pytest.raises(ValueError):
        decision_id({"결정문일련번호": "../x"})


def test_all_lists_stops_at_last_page_and_drops_duplicates():
    pages = {
        "1": [item(n, "2024.1.1.") for n in range(PAGE_SIZE)],
        "2": [item(PAGE_SIZE - 1, "2024.1.1."), item(PAGE_SIZE, "")],
    }
    asked = []

    class FakeClient:
        def get(self, _endpoint, params, **_kwargs):
            asked.append(params["page"])
            return {"Ppc": {"totalCnt": "101", "ppc": pages[params["page"]]}}

    assert len(fetch_all_lists(FakeClient())) == PAGE_SIZE + 1
    assert asked == ["1", "2"]
