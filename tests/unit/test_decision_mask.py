"""이름 가리기 테스트. 이름은 모두 지어낸 것이다."""

import pytest

from compliance_assistant.ingest.decision_mask import applicant_names, mask_decision


def text_of(record: dict) -> str:
    return "\n".join(mask_decision(record).sections.values())


def test_applicant_names_drop_numbers_and_keep_representative():
    got = applicant_names("㈜가나다라 (사업자등록번호 :      )대표자 홍길동")
    assert got == ["가나다라", "홍길동"]
    assert applicant_names("") == applicant_names(None) == []


@pytest.mark.parametrize(
    "written", ["㈜가나다라", "가나다라 주식회사", "가나 다라", "주식회사 가나다라"]
)
def test_applicant_name_is_masked_in_any_spelling(written):
    record = {"신청인": "㈜가나다라", "이유": f"{written}는 개인정보를 파기하지 않았다."}
    result = mask_decision(record)
    assert "가나" not in result.sections["이유"]
    assert "파기하지 않았다" in result.sections["이유"]
    assert result.usable


def test_other_companies_and_urls_are_masked():
    text = text_of({"이유": "피심인은 ㈜마바사에 위탁하고 www.example.com에 공개하였다."})
    assert "마바사" not in text and "example" not in text


def test_name_before_alias_is_masked_even_without_applicant():
    text = text_of({"이유": "공공기관인 가나다공단(이하 '피심인')은 조치를 하지 않았다."})
    assert "가나다공단" not in text


def test_private_fields_never_come_out():
    record = {
        "위원서명": "김아무개",
        "신청인": "가나다",
        "이유": "가나다의 위반",
        "별지": "박아무개",
    }
    assert "아무개" not in text_of(record)


@pytest.mark.parametrize(
    "text",
    [
        "피심인은 Foobar 서비스를 운영한다.",
        "피심인의 앱(이하 '가나다톡')에서 유출되었다.",
    ],
)
def test_leftover_names_make_it_unusable(text):
    assert not mask_decision({"이유": text}).usable


def test_unusable_when_applicant_name_is_not_found():
    assert not mask_decision({"신청인": "가나다", "이유": "에이비씨는 위반하였다."}).usable


def test_common_terms_are_not_suspicious():
    text = "피심인은 SQL Injection 공격을 받았다. 「개인정보 보호법」(이하 '보호법') 위반이다."
    assert mask_decision({"이유": text}).usable


def test_institution_names_are_masked():
    # 2026-12-24 표본을 읽다가 찾은 실수: 소속 병원 이름으로 어느 기관인지 드러났다
    text = text_of({"이유": "피심인 소속 가나병원 직원과 다라시청 직원이 게시하였다."})
    assert "가나병원" not in text and "다라시청" not in text


def test_alias_without_quotes_is_suspicious():
    # 2026-12-24 표본을 읽다가 찾은 실수: 따옴표가 없어서 별칭 검사를 지나갔다
    assert not mask_decision({"이유": "피심인 1(이하 가나시)은 지방자치단체이다."}).usable


def test_extra_names_are_masked_but_do_not_count_as_own_applicant():
    record = {"이유": "이용자가 '가나톡 계정 삭제'를 눌렀다."}
    assert "가나톡" not in mask_decision(record, ["가나톡"]).sections["이유"]
    # 남의 이름만 찾고 자기 신청인을 못 찾았으면 여전히 제외해야 한다
    record = {"신청인": "라마바", "이유": "가나톡에서 유출되었다."}
    assert not mask_decision(record, ["가나톡"]).usable


# 아래는 2026-12-24 코드 검토에서 찾은 구멍이다
@pytest.mark.parametrize(
    "text",
    [
        "가나다㈜에 위탁하고 라마바 주식회사는 보관했다.",
        "가나다(주)는 라마바㈜와 계약했다.",
        "주식회사 가나다 및 라마바 유한회사가 보관했다.",
    ],
)
def test_company_mark_on_either_side(text):
    masked = text_of({"이유": text})
    assert "가나다" not in masked and "라마바" not in masked


def test_word_before_front_mark_is_kept():
    assert text_of({"이유": "피심인은 ㈜가나다에 위탁했다."}).startswith("피심인은 ○○")


@pytest.mark.parametrize("alias", ["가나리서치조사", "한국개인정보협회"])
def test_alias_containing_a_common_word_is_still_suspicious(alias):
    assert not mask_decision({"이유": f"피심인(이하 '{alias}')은 위반했다."}).usable


def test_every_applicant_must_be_found():
    record = {"신청인": "1. 가나다\n2. 라마바", "이유": "가나다의 위반"}
    assert not mask_decision(record).usable
    # 대표자 이름만 찾은 것은 회사를 찾은 것이 아니다
    record = {"신청인": "가나다 대표자 홍길동", "이유": "홍길동이 운영한다."}
    assert not mask_decision(record).usable
