from compliance_assistant.rag.citations import Citation
from compliance_assistant.rag.marks import mark_lines

TEXT = """제36조(정정)
① 요구할 수 있다. 다만, 명시되어 있는 경우에는 요구할 수 없다. 그 밖의 문장.
1. 첫째 목적
가. 자세한 내용
2. 둘째 목적
2의2. 다른 목적
② 특별한 절차가 있는 경우를 제외하고는 알려야 한다."""


def cited(*citations):
    return [line.text[:3] for line in mark_lines(TEXT, citations) if line.cited]


def test_only_the_cited_paragraph_is_marked():
    assert cited(Citation(36, paragraph=2)) == ["② 특"]
    assert len(cited(Citation(36, paragraph=1))) == 5


def test_item_citation_marks_the_paragraph_head_and_that_item():
    assert cited(Citation(36, paragraph=1, item=1)) == ["① 요", "1. ", "가. "]
    # 제2호를 인용했을 때 제2호의2까지 긋지 않는다
    assert cited(Citation(36, paragraph=1, item=2)) == ["① 요", "2. "]


def test_article_only_citation_marks_text_without_paragraphs():
    assert cited(Citation(36)) == []
    lines = mark_lines("제3조(원칙)\n이 법의 원칙이다.", [Citation(3)])
    assert [line.cited for line in lines] == [False, True]


def test_exceptions_are_found_even_when_not_cited():
    found = [line.text[a:b] for line in mark_lines(TEXT, []) for a, b in line.exceptions]
    assert found == ["다만, 명시되어 있는 경우에는 요구할 수 없다.", "경우를 제외하고는"]
