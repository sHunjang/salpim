"""references.py 테스트. 조문 글은 모두 지어낸 것이다."""

from __future__ import annotations

import pytest

from compliance_assistant.rag.evalset import ArticleKey
from compliance_assistant.rag.references import add_linked, build_links, find_references
from compliance_assistant.rag.retrieval import SearchHit

LAWS = {"가짜 기본법": "000001", "가짜 기본법 시행령": "000002"}
NUMBERS = [(1, 0), (2, 0), (2, 2), (2, 3), (3, 0), (5, 0)]  # 제4조는 삭제되어 없다
ARTICLES = {law: [ArticleKey(law, a, b) for a, b in NUMBERS] for law in LAWS.values()}


def _refs(text: str, law_id: str = "000001") -> set[tuple[str, int, int]]:
    # 실제 조문처럼 제목을 붙인다. 제목의 제1조는 결과에 나오면 안 된다
    found = find_references("제1조(제목) " + text, law_id, LAWS, ARTICLES)
    return {(k.law_id[-1], k.article_no, k.branch_no) for k in found}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("제2조제1항을 위반한 자", {("1", 2, 0)}),
        ("제2조의2에 따른 조치", {("1", 2, 2)}),  # 가지번호를 놓치면 다른 조문이 된다
        ("제2조부터 제3조까지를 준용한다", {("1", 2, 0), ("1", 2, 2), ("1", 2, 3), ("1", 3, 0)}),
        ("제2조제1항부터 제3항까지 및 제5조", {("1", 2, 0), ("1", 5, 0)}),  # 항의 범위
        ("제4조에 따른다", set()),  # 삭제된 조문
        ("「다른 법」 제2조 및 제3조에 따른 기관", set()),  # 이어 적은 번호도 다른 법
        ("「다른 법」 제2조부터 제3조까지", set()),
        ("「다른 법」 제2조에 따른 기관은 제3조를 지킨다", {("1", 3, 0)}),  # 다시 우리 법
        ("「다른 법」 제2조에 따른 자 중 같은 법 제3조의 자", set()),
    ],
)
def test_references_in_law(text, expected):
    assert _refs(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("법 제2조 및 제3조에 따라", {("1", 2, 0), ("1", 3, 0)}),  # 시행령의 "법"은 모법
        ("제2조에 따른다", {("2", 2, 0)}),
        ("「가짜 기본법」(이하 “법”이라 한다) 제3조제5항", {("1", 3, 0)}),
        ("민법 제2조", {("2", 2, 0)}),  # 낫표 없는 다른 법은 구분하지 못한다 (알려진 한계)
    ],
)
def test_references_in_decree(text, expected):
    assert _refs(text, "000002") == expected


def _row(article: int, text: str) -> dict:
    return {
        "law_id": "000001",
        "law_name": "가짜 기본법",
        "article_no": article,
        "branch_no": 0,
        "text": text,
    }


def _hit(article: int) -> SearchHit:
    return SearchHit(ArticleKey("000001", article, 0), f"000001:{article}:0", 0.5)


ROWS = [_row(1, "제1조 의무"), _row(2, "제2조 의무"), _row(3, "제3조 제1조와 제2조를 위반한 자")]


def test_links_go_both_ways():
    """벌칙(제3조)에서 의무(제1조)로, 의무에서 벌칙으로 모두 갈 수 있다."""
    links = build_links(ROWS)
    assert {k.article_no for k in links[_hit(3).article]} == {1, 2}
    assert {k.article_no for k in links[_hit(1).article]} == {3}


def test_nearest_linked_article_is_added():
    """이어진 조문이 둘이면 질문과 더 가까운 제2조를 더하고, 원래 상위 조문은 그대로 둔다."""
    everything = [_hit(3), _hit(2), _hit(1)]
    result = add_linked([_hit(3)], everything, build_links(ROWS))
    assert [h.article.article_no for h in result] == [3, 2]


def test_article_already_found_is_not_repeated():
    links = build_links(ROWS)
    everything = [_hit(3), _hit(2), _hit(1)]
    result = add_linked(everything, everything, links)
    assert result == everything
    assert add_linked([], everything, links) == []
