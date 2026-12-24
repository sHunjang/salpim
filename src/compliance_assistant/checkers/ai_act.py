"""AI 고지·표시 의무와 고영향 AI 해당 여부를 답변으로 자가진단한다. LLM을 쓰지 않는다.

한 줄 요약:
    답을 참 / 거짓 / 모름(None) 셋으로 바꿔 조문의 조건대로 묶는다.
    모름 때문에 결론이 달라질 수 있으면 "직접 확인"이라고 한다.

왜 참·거짓 둘로 하지 않는지:
    모름을 "아니요"로 치면 의무가 있는데 없다고 안내할 수 있다. 다만 한 조건이 확실히
    거짓이면 나머지를 몰라도 결론은 거짓이다. (거짓 그리고 모름 = 거짓)

한계: 사용자가 답한 대로만 판정한다. 고영향 여부의 확인은 장관에게 요청할 수 있다(법 제33조).
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

CHECKLIST = Path(__file__).parents[3] / "config" / "checklists" / "ai_act.toml"

DONE = "done"  # 해당하고, 하고 있다고 답함
TODO = "todo"  # 해당하는데, 하지 않는다고 답함
APPLIES = "applies"  # 해당할 수 있음
MANUAL = "check"  # 직접 확인
NOT_APPLICABLE = "none"  # 답한 대로라면 해당하지 않음

NONE_OF_THEM, UNSURE_AREA = "none", "unsure"
NOTICE = (
    "답한 내용을 조문의 조건과 맞춰 본 결과이며, 법률 자문이나 위반 판단이 아닙니다. "
    "국방·국가안보 전용 AI처럼 법을 적용하지 않는 경우와 고시로 정한 예외는 따지지 않았습니다."
)

Tri = bool | None


@dataclass(frozen=True)
class Item:
    article: str
    name: str
    status: str
    note: str = ""


def all_of(*values: Tri) -> Tri:
    if False in values:
        return False
    return None if None in values else True


def any_of(*values: Tri) -> Tri:
    if True in values:
        return True
    return None if None in values else False


@cache
def load_checklist() -> dict[str, Any]:
    return tomllib.loads(CHECKLIST.read_text(encoding="utf-8"))


def check_ai(answers: Mapping[str, str], areas: Sequence[str]) -> list[Item]:
    """answers는 질문 id → yes/no/unsure, areas는 고른 영역의 id. 답하지 않은 것은 모름이다."""
    a = {
        q["id"]: {"yes": True, "no": False}.get(answers.get(q["id"], "unsure"))
        for q in load_checklist()["question"]
    }
    if a["provider"] is False:
        note = "제공하지 않는다고 답해, 사업자에게 정한 아래 의무는 살펴보지 않았습니다."
        return [Item("법 제2조 제7호", "인공지능사업자", NOT_APPLICABLE, note)]

    high = all_of(a["provider"], _in_area(areas), a["impact"])
    exempt = any_of(a["internal"], a["obvious"])
    items = [
        _high_impact(high),
        _duty(
            "법 제31조 제1항",
            "AI를 이용한다는 사실의 사전 고지",
            all_of(a["provider"], any_of(high, a["generative"])),
            exempt,
            a["notice_done"],
        ),
        _duty(
            "법 제31조 제2항",
            "생성형 AI가 만든 결과물이라는 표시",
            all_of(a["provider"], a["generative"]),
            exempt,
            a["label_done"],
        ),
        _duty(
            "법 제31조 제3항",
            "실제와 구분하기 어려운 결과물의 명확한 고지나 표시",
            all_of(a["provider"], a["realistic"]),
            exempt,
            a["clear_done"],
        ),
    ]
    if high is not False:
        items += _high_impact_duties(APPLIES if high else MANUAL)
    return items


def _in_area(areas: Sequence[str]) -> Tri:
    chosen = set(areas)
    if chosen - {NONE_OF_THEM, UNSURE_AREA}:
        return True
    # 아무것도 고르지 않은 것은 "없음"이 아니라 답하지 않은 것이다
    return False if chosen == {NONE_OF_THEM} else None


def _high_impact(high: Tri) -> Item:
    article, name = "법 제2조 제4호, 제33조 제1항", "고영향 AI 해당 여부"
    ask = "필요하면 과학기술정보통신부장관에게 확인을 요청할 수 있습니다."
    if high is False:
        note = "답한 대로라면 해당하지 않습니다. 쓰임새가 바뀌면 다시 확인하세요."
        return Item(article, name, NOT_APPLICABLE, note)
    if high is None:
        note = f"답만으로는 알 수 없습니다. {ask}"
        return Item(article, name, MANUAL, note)
    note = f"해당할 수 있습니다. {ask}"
    return Item(article, name, APPLIES, note)


def _duty(article: str, name: str, applies: Tri, exempt: Tri, done: Tri) -> Item:
    if applies is False:
        return Item(article, name, NOT_APPLICABLE)
    if applies is None:
        return Item(article, name, MANUAL, "답만으로는 해당하는지 알 수 없습니다.")
    if done:
        return Item(article, name, DONE)
    if exempt is not False:
        # 시행령 제23조제4항은 "적용하지 않을 수 있다"이다. 없어진다고 단정하지 않는다
        note = "예외(시행령 제23조 제4항)에 해당하면 적용되지 않을 수 있습니다."
        return Item(article, name, MANUAL, note)
    if done is None:
        return Item(article, name, MANUAL, "해당합니다. 하고 있는지 확인하세요.")
    return Item(article, name, TODO, "해당하는데 하고 있지 않다고 답했습니다.")


def _high_impact_duties(status: str) -> list[Item]:
    duties = [
        ("법 제34조 제1항 제1호", "위험관리방안"),
        ("법 제34조 제1항 제2호", "결과와 주요 기준, 학습용데이터 개요의 설명 방안"),
        ("법 제34조 제1항 제3호", "이용자 보호 방안"),
        ("법 제34조 제1항 제4호", "사람의 관리·감독"),
        (
            "법 제34조 제1항 제5호, 시행령 제27조 제2항",
            "조치를 확인할 수 있는 문서의 작성과 5년 보관",
        ),
        ("시행령 제27조 제1항", "위 조치의 주요 내용 게시"),
        ("법 제35조 제1항", "기본권 영향평가 (노력할 의무)"),
    ]
    note = "" if status == APPLIES else "고영향 AI라면 필요합니다."
    return [Item(article, name, status, note) for article, name in duties]
