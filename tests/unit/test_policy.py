import time

import pytest

from compliance_assistant.checkers.policy import FOUND, MANUAL, MISSING, check_policy


def status(text):
    return {i.article.removeprefix("제30조 제1항 "): i.status for i in check_policy(text).items}


def test_table_of_contents_is_not_enough():
    result = status("목차\n1. 개인정보의 처리 목적\n2. 보유 기간\n3. 파기 방법\n4. 정보주체의 권리")
    assert {result[k] for k in ("제1호", "제2호", "제3호의2", "제5호")} == {MISSING}


def test_evidence_is_the_text_below_the_heading():
    report = check_policy("1. 처리 목적\n회원 관리\n2. 보유 기간\n탈퇴할 때까지")
    assert [report.lines[i.line] for i in report.items if i.status == FOUND] == [
        "회원 관리",
        "탈퇴할 때까지",
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("개인정보 보호책임자: 홍길동, 02-000-0000", FOUND),
        ("개인정보 보호책임자\n홍길동\n이메일 a@example.com", FOUND),
        ("개인정보 보호책임자: 홍길동, 01012345678", FOUND),
        ("개인정보 보호책임자: 홍길동, 010 1234 5678", FOUND),
        ("개인정보 보호책임자: 홍길동", MANUAL),
        ("대표 전화 02-000-0000", MISSING),
    ],
)
def test_officer_needs_a_contact(text, expected):
    assert status(text)["제6호"] == expected


def test_optional_and_decree_items_are_never_missing():
    result = status("아무 내용도 없는 문서입니다.")
    assert {result[k] for k in ("제3호", "제4호", "제7호", "제8호")} == {MANUAL}


def test_short_noun_phrase_under_a_numbered_heading_is_content():
    text = "3. 개인정보의 파기\n전자 파일은 복구할 수 없게 삭제 후 파기\n4. 정보주체의 권리"
    assert status(text)["제3호의2"] == FOUND


@pytest.mark.parametrize("line", ["---", "|---|---|", "___"])
def test_divider_is_not_content(line):
    assert status(f"## 개인정보의 파기\n{line}\n## 보유 기간")["제3호의2"] == MISSING


def test_denied_right_is_not_found():
    assert status("정보주체는 열람을 요구할 수 없습니다.")["제5호"] == MISSING


@pytest.mark.parametrize(
    "unit", ["개인정보를 위해 ", "1", "a", "보호책임자", "정보", " ", "정보 1년 "]
)
def test_huge_single_line_is_fast(unit):
    # 느린 정규식 하나가 서버 전체를 멈출 수 있다
    text = "보호책임자 " + unit * (99_000 // len(unit))
    started = time.perf_counter()
    check_policy(text)
    assert time.perf_counter() - started < 2
