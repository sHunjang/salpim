import re
from pathlib import Path

import pytest

from compliance_assistant.checkers.ai_act import (
    APPLIES,
    DONE,
    MANUAL,
    NOT_APPLICABLE,
    TODO,
    all_of,
    any_of,
    check_ai,
    load_checklist,
)

NO = {q["id"]: "no" for q in load_checklist()["question"]} | {"provider": "yes"}


def run(areas=("none",), **answers):
    return {i.article: i.status for i in check_ai(NO | answers, areas)}


def test_unknown_decides_only_when_it_matters():
    assert all_of(False, None) is False and all_of(True, None) is None
    assert any_of(True, None) is True and any_of(False, None) is None


def test_not_a_provider_ends_early():
    (item,) = check_ai(NO | {"provider": "no", "generative": "yes"}, ["health"])
    assert item.status == NOT_APPLICABLE


def test_plain_ai_has_no_duty():
    assert set(run().values()) == {NOT_APPLICABLE}


def test_generative_needs_notice_and_label_but_not_deepfake_mark():
    result = run(generative="yes", label_done="yes")
    assert result["법 제31조 제1항"] == TODO
    assert result["법 제31조 제2항"] == DONE
    assert result["법 제31조 제3항"] == NOT_APPLICABLE


def test_realistic_output_counts_even_without_generative_ai():
    # 법 제31조제3항은 생성형이 아니라 "인공지능시스템"이라고 적었다
    assert run(realistic="yes")["법 제31조 제3항"] == TODO


@pytest.mark.parametrize("exception", ["internal", "obvious"])
@pytest.mark.parametrize("answer", ["yes", "unsure"])
def test_possible_exception_is_left_to_the_user(exception, answer):
    assert run(generative="yes", **{exception: answer})["법 제31조 제1항"] == MANUAL


@pytest.mark.parametrize(
    ("areas", "impact", "expected"),
    [
        (["judgement"], "yes", APPLIES),
        (["judgement"], "no", NOT_APPLICABLE),
        (["none"], "yes", NOT_APPLICABLE),
        (["judgement"], "unsure", MANUAL),
        (["unsure"], "yes", MANUAL),
        ([], "yes", MANUAL),
        (["unsure"], "no", NOT_APPLICABLE),
    ],
)
def test_high_impact_needs_both_area_and_impact(areas, impact, expected):
    result = run(areas, impact=impact)
    assert result["법 제2조 제4호, 제33조 제1항"] == expected
    # 고영향이 아니면 고영향 AI의 의무를 보여 주지 않는다
    assert ("법 제34조 제1항 제1호" in result) == (expected != NOT_APPLICABLE)


def test_high_impact_alone_requires_notice():
    assert run(["judgement"], impact="yes")["법 제31조 제1항"] == TODO


def test_no_answers_never_says_not_applicable():
    assert {i.status for i in check_ai({}, [])} == {MANUAL}


def test_every_cited_article_exists():
    """적어 둔 조문이 실제 법령에 있는지. 법령 원문은 레포에 없어 있는 곳에서만 돈다."""
    chunks = Path("data/processed/chunks.jsonl")
    if not chunks.exists():
        pytest.skip("법령 원문이 없습니다")
    from compliance_assistant.rag.citations import OK, Evidence, check_citation, find_citations
    from compliance_assistant.rag.retrieval import load_chunk_rows

    rows = load_chunk_rows(chunks)
    corpora = {
        "법": Evidence([r for r in rows if r["law_id"] == "014820"]),
        "시행령": Evidence([r for r in rows if r["law_id"] == "015032"]),
    }
    checklist = load_checklist()
    everything = NO | {"impact": "yes"}
    cited = [x["article"] for x in checklist["question"] + checklist["area"]]
    cited += [i.article for i in check_ai(everything, ["health"])]
    count = 0
    for text in cited:
        for law, part in re.findall(r"(시행령|법) (제[^법시]*)", text):
            for c in find_citations(part):
                assert check_citation(c, corpora[law]) == OK, text
                count += 1
    assert count > 30
