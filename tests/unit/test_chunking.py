"""chunking.py 테스트 (묶음 A: 조문을 글로 펼치기, 묶음 B: 조문을 청크로 만들기,
묶음 C: 긴 조문 나누기).

한 줄 요약:
    직접 지어낸 가짜 조문을 넣고, 기대한 글이 나오는지 확인한다.

왜 가짜 조문인가: 수집한 원문은 레포에 올리지 않는다. 모양(필드 이름, list/dict)만 실제와 같다.
"""

from __future__ import annotations

from datetime import date

import pytest

from compliance_assistant.rag.chunking import (
    article_text,
    build_chunks,
    flatten_paragraphs,
    line_level,
    parse_effective_dates,
    parse_heading,
    split_revision_tags,
    split_text,
)

# ── 1) 개정 표시 떼어 내기 ──────────────────────────────


@pytest.mark.parametrize(  # 같은 테스트를 표시 모양만 바꿔 가며 네 번 돌린다
    "tag",
    [
        "<개정 2023.3.14>",
        "<개정 2020.2.4, 2023.3.14>",
        "<신설 2023.3.14>",
        "<2023.3.14>",
    ],
)
def test_split_removes_each_tag_shape(tag):
    """실제 데이터에 있는 네 가지 모양을 모두 떼고, 표시는 원래 글자 그대로 돌려준다."""
    assert split_revision_tags(f"① 알려야 한다. {tag}") == ("① 알려야 한다.", [tag])


def test_split_without_tag_keeps_text():
    """개정 표시가 없으면 글은 그대로, 목록은 비어 있다."""
    assert split_revision_tags("1. 이용 목적") == ("1. 이용 목적", [])


def test_split_keeps_brackets_that_are_not_revisions():
    """꺾쇠여도 날짜가 없으면 본문이다. 지우면 법령 내용이 사라진다."""
    text = "<별표 1>에 따른 기준을 지킨다."
    assert split_revision_tags(text) == (text, [])


def test_split_collects_two_tags_in_order():
    """한 줄에 표시가 둘이면 둘 다, 나온 순서대로 모은다."""
    text = "② 보관한다. <신설 2020.2.4> <개정 2023.3.14>"
    assert split_revision_tags(text) == (
        "② 보관한다.",
        ["<신설 2020.2.4>", "<개정 2023.3.14>"],
    )


# ── 2) 항·호·목 펼치기 ─────────────────────────────────


def test_flatten_list_keeps_reading_order():
    """항이 list일 때: ①의 호와 목을 다 쓴 다음에 ②로 넘어간다."""
    paragraphs = [
        {
            "항번호": "①",
            "항내용": "① 다음을 지킨다.",
            "호": [
                {
                    "호번호": "1.",
                    "호내용": "1. 다음 자료",
                    "목": [
                        {"목번호": "가.", "목내용": "가. 이름"},
                        {"목번호": "나.", "목내용": "나. 주소"},
                    ],
                },
                {"호번호": "2.", "호내용": "2. 보관 기간"},
            ],
        },
        {"항번호": "②", "항내용": "② 기록한다."},
    ]
    assert flatten_paragraphs(paragraphs) == [
        "① 다음을 지킨다.",
        "1. 다음 자료",
        "가. 이름",
        "나. 주소",
        "2. 보관 기간",
        "② 기록한다.",
    ]


def test_flatten_dict_without_paragraph_text():
    """항이 dict일 때: "항내용"이 없어도 오류나 빈 줄 없이 호만 나온다 (정의 조문의 모양)."""
    paragraphs = {
        "호": [
            {"호번호": "1.", "호내용": "1. 첫째 용어"},
            {"호번호": "2.", "호내용": "2. 둘째 용어"},
        ]
    }
    assert flatten_paragraphs(paragraphs) == ["1. 첫째 용어", "2. 둘째 용어"]


def test_flatten_single_items_as_dict():
    """호와 목이 하나뿐이라 list가 아닌 dict로 와도 똑같이 펼친다."""
    paragraphs = {
        "항내용": "① 하나만 있다.",
        "호": {"호내용": "1. 하나뿐인 호", "목": {"목내용": "가. 하나뿐인 목"}},
    }
    assert flatten_paragraphs(paragraphs) == [
        "① 하나만 있다.",
        "1. 하나뿐인 호",
        "가. 하나뿐인 목",
    ]


def test_flatten_none_is_empty():
    """항이 없는 조문이면 빈 목록이다."""
    assert flatten_paragraphs(None) == []


# ── 3) 조문 하나의 본문 만들기 ───────────────────────────


def test_article_text_joins_lines_and_separates_tags():
    """조문내용이 첫 줄이고, 본문에는 개정 표시가 없다. 같은 표시는 한 번만 모은다."""
    unit = {
        "조문내용": "제10조(기록)",
        "항": [
            {"항내용": "① 기록한다. <개정 2023.3.14>"},
            {"항내용": "② 보관한다. <신설 2020.2.4>"},
            {"항내용": "③ 알린다. <개정 2023.3.14>"},
        ],
    }
    text, tags = article_text(unit)
    assert text == "제10조(기록)\n① 기록한다.\n② 보관한다.\n③ 알린다."
    assert tags == ["<개정 2023.3.14>", "<신설 2020.2.4>"]


def test_article_text_without_paragraphs():
    """ "항" 칸이 아예 없는 한 문장짜리 조문도 처리한다."""
    unit = {"조문내용": "제1조(목적) 이 법은 기록의 기준을 정한다."}
    assert article_text(unit) == ("제1조(목적) 이 법은 기록의 기준을 정한다.", [])


def test_article_text_drops_line_with_only_a_tag():
    """표시만 있던 줄은 떼고 나면 비므로, 본문에 빈 줄로 남지 않는다."""
    unit = {"조문내용": "제2조(정의)", "항": {"항내용": "<개정 2023.3.14>"}}
    assert article_text(unit) == ("제2조(정의)", ["<개정 2023.3.14>"])


# ── 4) 장·절 제목 읽기 ─────────────────────────────────────


def test_heading_kinds_and_deleted():
    """장과 절을 구분하고, 개정 표시는 떼고, 삭제된 장은 None을 돌려준다."""
    assert parse_heading("제7장 기록 위원회 <개정 2020.2.4>") == ("장", "제7장 기록 위원회")
    assert parse_heading("제1절 기록의 수집") == ("절", "제1절 기록의 수집")
    assert parse_heading("제6장 삭제 <2023.3.14>") is None


def test_heading_unknown_shape_stops():
    """처음 보는 모양이면 조용히 넘기지 않고 멈춘다."""
    with pytest.raises(ValueError, match="장·절"):
        parse_heading("부록")


# ── 5) 따로 시행되는 조문 읽기 ───────────────────────────────


def test_effective_dates_whole_and_part():
    """조문 전체와 일부(항, 호, 후단)를 구분한다. 날짜는 맨 앞의 것이 뒤까지 이어진다."""
    day = date(2026, 7, 21)
    assert parse_effective_dates("20260721:제3조제5항,제17조의2,제35조제1항 후단") == {
        (3, 0): [("제5항", day)],
        (17, 2): [("", day)],
        (35, 0): [("제1항 후단", day)],
    }


@pytest.mark.parametrize("empty", [None, ""])
def test_effective_dates_empty(empty):
    """따로 시행되는 조문이 없는 법령이다."""
    assert parse_effective_dates(empty) == {}


@pytest.mark.parametrize(
    "bad",
    [
        "제3조",  # 날짜가 없다
        "20260721:별표 1",  # 조문이 아니다
        "20260721:제3조부터 제5조까지",  # 범위 표현은 아직 다루지 않는다
        "20261340:제3조",  # 없는 날짜다
    ],
)
def test_effective_dates_unknown_shape_stops(bad):
    """잘못 읽느니 멈춘다. 시행 전 조문을 시행 중이라고 답하는 것을 막는다."""
    with pytest.raises(ValueError):
        parse_effective_dates(bad)


# ── 6) 청크 만들기 ─────────────────────────────────────────


def _law(units: list[dict], article_dates: str | None = None) -> dict:
    """가짜 법령 하나를 만든다. 겉모양은 실제 응답과 같다."""
    return {
        "법령": {
            "기본정보": {
                "법령ID": "999999",
                "법령명_한글": "가짜 기록법",
                "공포번호": "123",
                "공포일자": "20260120",
                "시행일자": "20260122",
                "조문시행일자문자열": article_dates,
            },
            "조문": {"조문단위": units},
        }
    }


def _heading(text: str) -> dict:
    return {"조문여부": "전문", "조문번호": "1", "조문내용": text}


def _article(no: str, text: str, branch: str | None = None, title: str | None = None) -> dict:
    return {
        "조문여부": "조문",
        "조문번호": no,
        "조문가지번호": branch,
        "조문제목": title,
        "조문내용": text,
        # 실제 데이터처럼, 따로 시행되는 조문에도 법령 시행일이 적혀 있다 (믿으면 안 되는 칸)
        "조문시행일자": "20260122",
    }


def test_chunk_has_citation_key_and_law_info():
    """인용에 필요한 값(법령ID, 조, 가지번호)과 버전 정보가 모두 들어간다."""
    units = [_article("7", "제7조의2(보관) 기록을 보관한다. <개정 2023.3.14>", "2", "보관")]
    (chunk,) = build_chunks(_law(units))  # (chunk,) = : 정확히 1개여야 통과한다
    assert chunk.chunk_id == "999999:7:2"
    assert (chunk.law_id, chunk.article_no, chunk.branch_no) == ("999999", 7, 2)
    assert (chunk.law_name, chunk.title) == ("가짜 기록법", "보관")
    assert chunk.text == "제7조의2(보관) 기록을 보관한다."
    assert chunk.revision_tags == ("<개정 2023.3.14>",)
    assert (chunk.promulgation_no, chunk.promulgation_date) == ("123", date(2026, 1, 20))


def test_chapter_and_section_follow_position():
    """조문에는 바로 위의 장·절이 붙는다. 장이 바뀌면 앞 장의 절은 떼어진다."""
    units = [
        _article("1", "제1조 장이 나오기 전"),
        _heading("제1장 총칙"),
        _article("2", "제2조 장만 있음"),
        _heading("제1절 수집"),
        _article("3", "제3조 절도 있음"),
        _heading("제2장 보칙"),
        _article("4", "제4조 새 장"),
    ]
    assert [(c.chapter, c.section) for c in build_chunks(_law(units))] == [
        (None, None),
        ("제1장 총칙", None),
        ("제1장 총칙", "제1절 수집"),
        ("제2장 보칙", None),
    ]


def test_deleted_chapter_keeps_previous_chapter():
    """ "제2장 삭제" 뒤의 조문에 "삭제"라는 장이 붙지 않고, 앞의 장이 이어진다."""
    units = [
        _heading("제1장 권리"),
        _heading("제2장 삭제 <2023.3.14>"),
        _article("5", "제5조 자료를 낸다."),
    ]
    assert build_chunks(_law(units))[0].chapter == "제1장 권리"


def test_deleted_article_is_skipped_but_title_word_is_not():
    """삭제된 조문만 빠진다. 제목에 "삭제"라는 단어가 있는 조문은 남아야 한다."""
    units = [
        _article("8", "제8조 삭제 <2020.2.4>"),
        _article("28", "제28조의6 삭제 <2023.3.14>", "6"),
        _article("36", "제36조(기록의 정정ㆍ삭제)"),
    ]
    assert [c.article_no for c in build_chunks(_law(units))] == [36]


def test_effective_date_comes_from_law_info_not_article_field():
    """조문 전체가 늦게 시행되면 날짜를 바꾸고, 일부만 늦으면 그 부분을 따로 적는다."""
    units = [_article("1", "제1조 가"), _article("2", "제2조 나"), _article("3", "제3조 다")]
    late = date(2026, 7, 21)
    first, second, third = build_chunks(_law(units, "20260721:제2조,제3조제5항"))
    assert (first.effective_date, first.partial_effective_dates) == (date(2026, 1, 22), ())
    assert (second.effective_date, second.partial_effective_dates) == (late, ())
    assert third.effective_date == date(2026, 1, 22)
    assert third.partial_effective_dates == (("제5항", late),)


def test_effective_date_for_missing_article_stops():
    """시행일 목록에 있는 조문이 본문에 없으면 잘못 읽은 것이므로 멈춘다."""
    with pytest.raises(ValueError, match="찾지 못했습니다"):
        build_chunks(_law([_article("1", "제1조 가")], "20260721:제99조"))


# ── 7) 긴 조문 나누기 ───────────────────────────────────────


@pytest.mark.parametrize(
    ("line", "level"),
    [("① 항", 1), ("㉑ 항", 1), ("1. 호", 2), ("1의2. 호", 2), ("가. 목", 3), ("제1조(목적)", 0)],
)
def test_line_level(line, level):
    """줄 맨 앞의 번호로 항·호·목을 구분한다."""
    assert line_level(line) == level


def test_split_text_short_is_unchanged():
    """한도와 길이가 딱 같으면 나누지 않는다."""
    text = "제1조\n① 가나다"
    assert split_text(text, len(text)) == [text]


def test_split_text_cuts_between_paragraphs_and_repeats_title():
    """항 경계에서 자르고, 조각마다 조문 제목을 다시 붙인다."""
    text = "제1조(기록)\n① 가가가가가\n② 나나나나나\n③ 다다다다다"
    assert split_text(text, 24) == [
        "제1조(기록)\n① 가가가가가\n② 나나나나나",
        "제1조(기록)\n③ 다다다다다",
    ]


def test_split_text_moves_whole_paragraph_to_next_piece():
    """②의 앞부분이 남은 자리에 들어가더라도, 통째로 들어갈 수 있는 다음 조각으로 옮긴다."""
    text = "제1조\n① 가가가가가\n② 나나\n1. 라라\n2. 마마"
    assert split_text(text, 22) == [
        "제1조\n① 가가가가가",
        "제1조\n② 나나\n1. 라라\n2. 마마",
    ]


def test_split_text_repeats_parent_paragraph_when_items_are_cut():
    """항 하나가 너무 크면 호에서 자르고, 조각마다 그 항의 첫 줄을 다시 붙인다."""
    text = "제75조(과태료)\n② 벌금 대상\n1. 가가가가가\n2. 나나나나나\n3. 다다다다다"
    pieces = split_text(text, 36)
    assert pieces == [
        "제75조(과태료)\n② 벌금 대상\n1. 가가가가가\n2. 나나나나나",
        "제75조(과태료)\n② 벌금 대상\n3. 다다다다다",
    ]


def test_split_text_repeats_item_for_subitems():
    """목에서 잘리면 항과 호를 모두 다시 붙인다. 앞에 있던 다른 호는 붙이지 않는다."""
    text = "제2조\n① 항\n1. 앞의 호\n2. 뒤의 호\n가. 가가가\n나. 나나나"
    assert split_text(text, 30) == [
        "제2조\n① 항\n1. 앞의 호\n2. 뒤의 호\n가. 가가가",
        "제2조\n① 항\n2. 뒤의 호\n나. 나나나",
    ]


def test_split_text_without_paragraph_numbers():
    """항 없이 호만 있는 조문(정의 조문)은 호 경계에서 나눈다."""
    text = "제2조(정의)\n1. 가가가가\n2. 나나나나\n3. 다다다다"
    assert split_text(text, 24) == [
        "제2조(정의)\n1. 가가가가\n2. 나나나나",
        "제2조(정의)\n3. 다다다다",
    ]


@pytest.mark.parametrize("text", ["제1조 " + "가" * 50, "제1조\n① " + "가" * 50])
def test_split_text_keeps_one_long_line_whole(text):
    """한 줄이 한도보다 길어도 문장 중간을 자르거나 내용을 버리지 않는다."""
    assert split_text(text, 20) == [text]


def test_build_chunks_numbers_pieces_and_keeps_citation():
    """나뉜 조각은 #1, #2가 붙고, 인용 키와 시행일은 모두 같다. 짧은 조문에는 #이 없다."""
    long_article = _article("3", "제3조(기록)")
    long_article["항"] = [{"항내용": "① " + "가" * 20}, {"항내용": "② " + "나" * 20}]
    units = [_article("1", "제1조 짧다"), long_article]
    chunks = build_chunks(_law(units, "20260721:제3조제2항"), max_chars=35)
    assert [c.chunk_id for c in chunks] == ["999999:1:0", "999999:3:0#1", "999999:3:0#2"]
    assert {(c.law_id, c.article_no, c.branch_no) for c in chunks[1:]} == {("999999", 3, 0)}
    assert all(c.partial_effective_dates for c in chunks[1:])
