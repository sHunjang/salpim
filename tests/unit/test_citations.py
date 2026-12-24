"""citations.py 테스트. 조문은 모양만 흉내 낸 가짜이고, 오류는 #19의 답변에서 나온 유형이다."""

from __future__ import annotations

import pytest

from compliance_assistant.rag.citations import (
    MENTIONED,
    NO_ARTICLE,
    NO_PART,
    NOT_GIVEN,
    OK,
    UNNUMBERED,
    Evidence,
    check_answer,
    check_citation,
    find_citations,
    find_quantities,
)


def row(article, text, branch=0, law="가나 보호법", law_id="1"):
    return {
        "law_id": law_id,
        "law_name": law,
        "article_no": article,
        "branch_no": branch,
        "text": text,
    }


NOTICE = row(
    34, "제34조(통지)\n① 다음 각 호를 알려야 한다.\n1. 항목\n2. 시점\n② 삭제\n③ 법 제40조에 따른다."
)
FINE = [
    row(75, "제75조(과태료)\n① 다음 각 호의 자에게는 5천만원 이하의 과태료를 부과한다.\n1. 가"),
    row(75, "제75조(과태료)\n② 다음 각 호의 자에게는 3천만원 이하의 과태료를 부과한다.\n17. 나"),
]
DAMAGE = row(39, "제39조의2(배상)\n① 300만원 이하의 범위에서 청구할 수 있다.", branch=2)
DEFINE = row(2, "제2조(정의) 뜻은 다음과 같다.\n4. 고영향\n가. 에너지")
EVIDENCE = Evidence([NOTICE, *FINE, DAMAGE, DEFINE])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("제34조제1항제2호", ["제34조제1항제2호"]),
        ("제 34 조 제 1 항", ["제34조제1항"]),
        ("제34조 ①항", ["제34조제1항"]),
        ("제28조의8 ①", ["제28조의8제1항"]),
        ("제 37 조의 2 제 1 항", ["제37조의2제1항"]),
        ("제34조 1항, 2항, 4항", ["제34조제1항", "제34조제2항", "제34조제4항"]),
        ("제75조 ②17호", ["제75조제2항제17호"]),
        ("제43조①1, ②", ["제43조제1항제1호", "제43조제2항"]),
        ("제24조 ①항 1, 2, 3호", ["제24조제1항제1호", "제24조제1항제2호", "제24조제1항제3호"]),
        ("제34조에 따라 알린다. 또한 제 4 항에 따라", ["제34조제4항"]),
        ("제2항에 따라 알린다 (제34조)", ["제34조제2항", "제34조"]),
        ("근거: 제③항", ["제3항"]),
        ("매출액 1조원, 3가지 사항, 1개 항목", []),
    ],
)
def test_find_citations(text, expected):
    assert [str(c) for c in find_citations(text)] == expected


@pytest.mark.parametrize(
    ("text", "value", "unit"),
    [
        ("3천만원", 30_000_000, "원"),
        ("3,000만 원", 30_000_000, "원"),
        ("3 천만원", 30_000_000, "원"),
        ("1억 5천만원", 150_000_000, "원"),
        ("1조원", 10**12, "원"),
        ("100 만명", 1_000_000, "명"),
        ("5 배를 넘지", 5, "배"),
        ("3개월간", 3, "개월"),
    ],
)
def test_find_quantities(text, value, unit):
    [q] = find_quantities(text)
    assert (q.value, q.unit) == (value, unit)


@pytest.mark.parametrize(
    ("text", "status"),
    [
        ("제34조 제1항 제2호", OK),
        ("제2조 제4호", OK),
        ("제2조 제1항 제4호", NO_PART),  # 제2조에는 항이 없다
        ("제34조 제2항", NO_PART),  # 삭제된 항
        ("제75조 제2항 제12호", NO_PART),
        ("제75조 제2항 제17호", OK),  # 두 번째 조각에 있는 호
        ("제40조", MENTIONED),
        ("제39조", NOT_GIVEN),  # 제39조의2와 헷갈리면 안 된다
        ("제99조", NO_ARTICLE),
        ("제3항", UNNUMBERED),
        ("시행령 제34조", NO_ARTICLE),  # 근거는 법인데 시행령이라고 적었다
    ],
)
def test_check_citation(text, status):
    corpus = Evidence([NOTICE, *FINE, DAMAGE, DEFINE, row(39, "제39조(책임)\n① 청구한다.")])
    [c] = find_citations(text)
    assert check_citation(c, EVIDENCE, corpus) == status


def test_wrong_amount_is_caught():
    """300만원을 3000만원으로 적은 답."""
    report = check_answer("제39조의2 제1항에 따라 3000만원 이하를 청구합니다.", Evidence([DAMAGE]))
    assert [q.text for q in report.missing_quantities] == ["3000만원"]


def test_amount_from_other_paragraph_is_caught():
    """5천만원은 근거에 있지만 제1항의 금액이다. 인용한 제2항은 3천만원이다."""
    report = check_answer("5천만원 이하의 과태료입니다 (제75조 제2항 17호).", EVIDENCE)
    assert not report.missing_quantities
    assert [q.text for q in report.misplaced_quantities] == ["5천만원"]
    assert not check_answer("3,000만원 이하입니다 (제75조 제2항).", EVIDENCE).problems


def test_number_repeated_from_question_is_allowed():
    question = "직원이 7명인데 알려야 하나요?"
    assert not check_answer("7명이어도 알려야 합니다 (제34조 제1항).", EVIDENCE, question).problems


def test_answer_without_citation_is_marked():
    assert check_answer("알려야 합니다.", EVIDENCE).problems == ["인용한 조문이 없음"]
