"""개인정보 가리기 테스트. 번호는 모두 지어낸 것이다."""

import io
import logging

import pytest

from compliance_assistant.security.pii import install_log_masking, mask_pii


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("주민번호는900101-1234567입니다", "주민번호는[주민등록번호]입니다"),
        ("０１０－１２３４－５６７８로 연락", "[전화번호]로 연락"),
        ("02)345-6789", "[전화번호]"),
        ("a.b@example.com으로", "[이메일]으로"),
        ("카드 4111 1111 1111 1111", "카드 [카드번호]"),
        ("계좌 110-123-456789", "계좌 [계좌번호]"),
        ("여권 M12345678", "여권 [여권번호]"),
        ("면허 11-22-333333-44", "면허 [운전면허번호]"),
        # 아래는 첫 채점 뒤에 찾은 허점이다
        ("010 - 1234 - 5678", "[전화번호]"),
        ("010\u200b1234\u200b5678", "[전화번호]"),  # 사이에 보이지 않는 글자
        ("0082-10-1234-5678", "[전화번호]"),
        ("hong\u200bgil@example.com으로", "[이메일]으로"),
        ("계좌번호: 110 123 456789", "계좌번호: [계좌번호]"),
        ("접수는 110-123-456789 계좌로", "접수는 [계좌번호] 계좌로"),
        ("900101-1XXXXXX", "[주민등록번호]"),
        ("4111.1111.1111.1111", "[카드번호]"),
        (
            "계좌번호를 알려드리면 다음과 같습니다 110-123-456789",
            "계좌번호를 알려드리면 다음과 같습니다 [계좌번호]",
        ),
    ],
)
def test_masks_only_the_number(text, expected):
    assert mask_pii(text).text == expected


@pytest.mark.parametrize(
    "text",
    [
        "제28조의8제1항제2호",
        "2026-12-24 입금",
        "2021 2022 2023 2024년 통계",  # 카드번호처럼 네 자리씩 넷
        "은행 과태료 50000000000원",
        "안건번호 제2025-013-044호",
        "사건 1234567890123",  # 13자리지만 34월은 없다
        "입금한 회사 123-45-67890",
        "고객센터 1588-1234",
        "입금액 12345678901 원",
        "입금 2026-12-24 14:30",
        "입금 2026 12 24 14시",
        "은행 2021 2022 2023년 통계",
        "환불할 주문번호 2026122412345",
        "통장 사본 3부 2025-013-044",
        "",
    ],
)
def test_leaves_other_numbers(text):
    assert mask_pii(text).text == text


def test_counts_do_not_hold_values():
    result = mask_pii("010-1111-2222, 010-3333-4444, a@example.com")
    assert result.counts == {"email": 1, "phone": 2}


def test_masking_twice_changes_nothing():
    once = mask_pii("환불 계좌 110-123-456789, 010-1234-5678").text
    assert mask_pii(once).text == once


@pytest.fixture
def log():
    """로그 설정은 프로그램 전체에 걸리므로, 시험이 끝나면 되돌린다."""
    before = logging.getLogRecordFactory()
    install_log_masking()
    installed = logging.getLogRecordFactory()
    install_log_masking()
    assert logging.getLogRecordFactory() is installed  # 두 번 불러도 겹치지 않는다
    out = io.StringIO()
    logger = logging.Logger("test")
    logger.addHandler(logging.StreamHandler(out))
    yield logger, out
    logging.setLogRecordFactory(before)


def test_logs_are_masked(log):
    logger, out = log
    logger.warning("메일 a@example.com")
    logger.warning("%s %d건 %.1f초", "010-1234-5678", 3, 0.5)
    logger.warning("%(who)s", {"who": "900101-1234567"})
    logger.warning("값 %s", ValueError("010-1234-5678"))
    assert out.getvalue() == "메일 [이메일]\n[전화번호] 3건 0.5초\n[주민등록번호]\n값 [전화번호]\n"


def test_log_uses_the_whole_sentence(log):
    logger, out = log
    logger.info("환불 계좌 %s", "110-123-456789")
    logger.info("010-%s", "1234-5678")
    logger.info("id=%d", 9001011234567)
    assert out.getvalue() == "환불 계좌 [계좌번호]\n[전화번호]\nid=[주민등록번호]\n"


def test_broken_log_neither_raises_nor_leaks(log, capsys):
    class Broken:
        def __str__(self):
            raise ValueError("010-1234-5678")

    logger, out = log
    logger.info("%s", Broken())
    logger.info("%d", "010-1234-5678")
    assert out.getvalue().count("내용을 지움") == 2
    assert "1234" not in out.getvalue() + capsys.readouterr().err


def test_access_log_drops_the_query(log):
    _, out = log
    logger = logging.Logger("uvicorn.access")
    logger.addHandler(logging.StreamHandler(out))
    form = '%s - "%s %s HTTP/%s" %d'
    logger.info(form, "127.0.0.1:1", "GET", "/a?q=%20010+1234+5678", "1.1", 200)
    assert out.getvalue() == '127.0.0.1:1 - "GET /a?[생략] HTTP/1.1" 200\n'


def test_tracebacks_are_masked(log):
    logger, out = log
    try:
        raise ValueError("a@example.com, 010-1234-5678")
    except ValueError:
        logger.exception("실패")
    assert "ValueError: [이메일], [전화번호]" in out.getvalue()
    assert "example.com" not in out.getvalue()  # 코드 줄에 적힌 값도 가린다
