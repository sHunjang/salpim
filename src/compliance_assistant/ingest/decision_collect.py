"""개인정보보호위원회 결정문을 "조금만" 골라 받는 로직 (이슈 #25).

한 줄 요약:
    목록에서 의결 연도가 고루 섞이게 몇 건을 고르고, 고른 것만 본문을 받는다.

왜 연도를 섞는가:
    2025년부터는 처분받은 곳의 이름을 공개하는 것이 기본이라, 예전 결정문과 이름 표기가
    다를 수 있다. 최근 것이나 옛날 것만 보면 이름 가리는 방법을 잘못 정하게 된다.

여기서 받은 원문에는 기업명과 위원 이름이 들어 있을 수 있다.
data/raw(깃 제외)에만 두고, 화면·로그·검색 색인에는 그대로 내보내지 않는다.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from compliance_assistant.ingest.law_api import LawApiClient
from compliance_assistant.ingest.law_collect import find_items

QUERY = "시정조치"
PAGE_SIZE = 100  # API가 한 번에 주는 최대 건수
_DATE = re.compile(r"^\s*(\d{4})\s*[.\-]\s*(\d{1,2})\s*[.\-]\s*(\d{1,2})\s*\.?\s*$")
_ID = re.compile(r"^\d+$")


def parse_date(text: str | None) -> date | None:
    """ "2024.7.24." 같은 글자를 날짜로 바꾼다. 비었거나 이상하면 None(모름).

    글자 그대로 비교하면 "2026.9.9."가 "2026.11.25."보다 뒤라고 잘못 판단한다. 그래서 바꾼다.
    """
    m = _DATE.match(text or "")
    if not m:
        return None
    try:
        return date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:  # 13월처럼 없는 날짜
        return None


def decision_id(item: dict) -> str:
    """결정문 번호를 꺼낸다. 숫자가 아니면 멈춘다 (번호가 저장 파일 이름에 쓰이기 때문)."""
    value = str(item.get("결정문일련번호", "")).strip()
    if not _ID.match(value):
        raise ValueError("결정문일련번호가 숫자가 아닙니다")
    return value


def pick_sample(items: list[dict], limit: int) -> list[dict]:
    """최근 연도부터 한 건씩 돌아가며 고른다. 의결일이 빈 건은 맨 마지막 묶음으로 친다.

    예) 2026, 2025, 2024, ..., 날짜 없음, 다시 2025, 2024, ...
    무작위가 아니라서 같은 목록이면 항상 같은 표본이 나온다.
    """
    groups: dict[int, list[dict]] = defaultdict(list)
    for item in items:
        day = parse_date(item.get("의결일"))
        groups[day.year if day else 0].append(item)
    queues = [groups[year] for year in sorted(groups, reverse=True)]
    picked: list[dict] = []
    turn = 0
    while len(picked) < limit and any(turn < len(q) for q in queues):
        picked += [q[turn] for q in queues if turn < len(q)]
        turn += 1
    return picked[:limit]


def fetch_list(client: LawApiClient, page: int = 1, *, refresh: bool = False) -> list[dict]:
    """시정조치 결정문 목록 한 쪽(최대 100건)을 받는다."""
    data = client.get(
        "lawSearch.do",
        {
            "target": "ppc",
            "type": "JSON",
            "search": "1",  # 1: 안건명에서 찾기
            "query": QUERY,
            "display": str(PAGE_SIZE),
            "page": str(page),
        },
        cache_name=f"list_{page}",
        refresh=refresh,
    )
    return find_items(data)[1]


def fetch_all_lists(
    client: LawApiClient, *, max_pages: int = 20, refresh: bool = False
) -> list[dict]:
    """목록을 끝까지 받아 합친다. 같은 번호가 두 번 나오면 한 번만 남긴다.

    한 쪽이 PAGE_SIZE보다 적게 오면 마지막 쪽이다. max_pages는 끝없이 부르지 않게 하는 안전장치다.
    새 결정문이 올라오면 쪽마다 내용이 밀리므로, refresh면 모든 쪽을 함께 다시 받는다.
    """
    found: dict[str, dict] = {}
    for page in range(1, max_pages + 1):
        items = fetch_list(client, page, refresh=refresh)
        for item in items:
            found.setdefault(decision_id(item), item)
        if len(items) < PAGE_SIZE:
            break
    return list(found.values())


def fetch_body(client: LawApiClient, number: str, *, refresh: bool = False) -> dict:
    """결정문 한 건의 본문을 받는다."""
    return client.get(
        "lawService.do",
        {"target": "ppc", "ID": number, "type": "JSON"},
        cache_name=f"ppc_{number}",
        refresh=refresh,
    )
