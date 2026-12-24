"""글 속의 개인정보(주민등록번호, 전화번호 등)를 찾아 가린다.

한 줄 요약:
    "010-1234-5678로 전화가 와요" → "[전화번호]로 전화가 와요"

순서:
    1. 전각 숫자(０１０)나 여러 모양의 줄표를 보통 글자로 바꾸고,
       보이지 않는 글자를 뺀 사본을 만든다.
    2. 사본에서 번호 모양을 찾는다. 먼저 찾은 종류가 자리를 차지한다.
    3. 원래 글의 같은 자리를 [전화번호] 같은 표시로 바꾼다.

왜 이렇게 했는지:
    - 법률 질문에는 조문 번호, 날짜, 금액이 많다. 숫자를 모두 가리면 질문의 뜻이 사라진다.
      그래서 자릿수와 앞뒤 글자까지 맞을 때만 가린다.
    - 계좌번호는 은행마다 모양이 달라 안건번호와 구분되지 않는다. "계좌", "입금" 같은 말이
      가까이 있을 때만 가린다.

한계: 이름, 주소, 말로 풀어 쓴 번호("공일공…")는 찾지 못한다.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

LABELS = {
    "email": "이메일",
    "rrn": "주민등록번호",
    "license": "운전면허번호",
    "card": "카드번호",
    "phone": "전화번호",
    "passport": "여권번호",
    "account": "계좌번호",
}

# 찾기 전에 보통 글자로 바꿀 것 (한 글자를 한 글자로)
_NORMALIZE = str.maketrans(
    "０１２３４５６７８９－‐‑‒–—−＠．　＋（）＊", "0123456789-------@. +()*"
) | {0xA0: " "}
_INVISIBLE = frozenset("\u200b\u200c\u200d\u2060\ufeff\u00ad")  # 폭이 없어 눈에 안 보이는 글자
# \b를 쓰지 않는 이유: 한글도 "낱말 글자"라서 "번호는010…로"의 경계를 찾지 못한다
_EMAIL = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]{1,64}(?:@|%40)[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})+"
)
# 생년월일 6자리(월·일이 실제로 있는 값) + 성별·외국인 자리(1~8) + 6자리. 뒷자리가 *나 X여도 가린다
_RRN = re.compile(
    r"(?<!\d)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\s?-?\s?[1-8][\d*Xx]{6}(?![\d*])"
)
_LICENSE = re.compile(r"(?<![\d-])\d{2}-\d{2}-\d{6}-\d{2}(?![\d-])")
_CARD = re.compile(
    r"(?<![\d-])(?:\d{4}(?P<a>[-. ]?)\d{4}(?P=a)\d{4}(?P=a)\d{4}"
    r"|3[47]\d{2}(?P<b>[- ]?)\d{6}(?P=b)\d{5})(?![\d-])"
)
# 휴대전화, 지역번호, 070, 050x. 1588 같은 대표번호는 회사 번호라 가리지 않는다
_PHONE = re.compile(
    r"(?<!\d)(?<!\d[-.,])(?:(?:\+|00)?82[-. ]?\(?0?\)?|0)(?:1[016789]|2|[3-6][1-5]|70|50\d)"
    r"[-.)\s]{0,3}\d{3,4}[-.\s]{0,3}\d{4}(?!\d)"
)
_PASSPORT = re.compile(r"(?<![A-Za-z0-9])[MSRODG](?:\d{8}|\d{3}[A-Z]\d{4})(?![A-Za-z0-9])")
_ACCOUNT = re.compile(
    r"(?<![\d-])(?:\d{2,6}(?P<s> ?- ?| )\d{2,8}(?:(?P=s)\d{2,8}){1,2}|\d{10,14})(?![\d-]|\s?원)"
)
_ACCOUNT_CUE = re.compile(r"계좌|입금|송금|이체|환불|은행|뱅크|통장")
# 계좌 이야기 옆에 있어도 계좌가 아닌 번호: "주문번호 …"와 "2025-013-044" 같은 안건번호
_OTHER_NUMBER = re.compile(r"(?:주문|운송장|송장|접수|안건|사건|문서)\s?번호[는은이:\s]*제?$")
_CASE_NO = re.compile(r"(?:19|20)\d{2}-\d{3}-\d{3}")
_DATE_OR_YEARS = re.compile(
    r"(?:19|20)\d{2}\D{1,3}(?:0?[1-9]|1[0-2])\D{1,3}(?:0?[1-9]|[12]\d|3[01])(?!\d)"
    r"|(?:(?:19|20)\d{2}\D{0,3}){3,4}$"
)
_BUSINESS_NO = re.compile(r"\d{3}-\d{2}-\d{5}")  # 사업자등록번호는 개인이 아니라 사업체의 번호


@dataclass(frozen=True)
class Found:
    kind: str
    start: int
    end: int


@dataclass(frozen=True)
class Masked:
    text: str
    counts: dict[str, int]  # 종류별로 몇 개를 가렸는지. 값은 담지 않는다


def _luhn(number: str) -> bool:
    """카드번호의 마지막 자리가 맞는지 확인하는 표준 계산(룬 알고리즘)."""
    digits = [int(c) for c in reversed(number) if c.isdigit()]
    return sum(d if i % 2 == 0 else sum(divmod(d * 2, 10)) for i, d in enumerate(digits)) % 10 == 0


def _is_card(m: re.Match[str]) -> bool:
    # 줄표로 묶여 있으면 카드 모양이 분명하다. 아니면 "2021 2022 2023 2024"일 수 있어 계산으로 확인
    return "-" in m.group() or _luhn(m.group())


def _is_account(m: re.Match[str]) -> bool:
    number = m.group()
    if not 10 <= sum(c.isdigit() for c in number) <= 16 or _BUSINESS_NO.fullmatch(number):
        return False
    before = m.string[max(0, m.start() - 30) : m.start()]
    if _OTHER_NUMBER.search(before) or _CASE_NO.fullmatch(number) or _DATE_OR_YEARS.match(number):
        return False
    around = before + "\n" + m.string[m.end() : m.end() + 10]
    return bool(_ACCOUNT_CUE.search(around))


# 앞에 있는 종류가 먼저 자리를 차지한다. 계좌번호는 가장 느슨해서 마지막이다
_RULES = (
    ("email", _EMAIL, None),
    ("rrn", _RRN, None),
    ("license", _LICENSE, None),
    ("card", _CARD, _is_card),
    ("phone", _PHONE, None),
    ("passport", _PASSPORT, None),
    ("account", _ACCOUNT, _is_account),
)


def find_pii(text: str) -> list[Found]:
    """개인정보의 종류와 자리를 앞에서부터 돌려준다. 서로 겹치지 않는다."""
    # places[i] = 사본의 i번째 글자가 원래 글의 몇 번째 글자인지
    places = [i for i, c in enumerate(text) if c not in _INVISIBLE]
    copy = "".join(text[i] for i in places).translate(_NORMALIZE)
    found: list[Found] = []
    for kind, pattern, check in _RULES:
        for m in pattern.finditer(copy):
            overlaps = any(m.start() < f.end and f.start < m.end() for f in found)
            if not overlaps and (check is None or check(m)):
                found.append(Found(kind, m.start(), m.end()))
    found.sort(key=lambda f: f.start)
    return [Found(f.kind, places[f.start], places[f.end - 1] + 1) for f in found]


def mask_pii(text: str) -> Masked:
    """개인정보를 [전화번호] 같은 표시로 바꾼 글과, 종류별 개수를 돌려준다."""
    found = find_pii(text)
    parts, last = [], 0
    for f in found:
        parts += [text[last : f.start], f"[{LABELS[f.kind]}]"]
        last = f.end
    return Masked("".join([*parts, text[last:]]), dict(Counter(f.kind for f in found)))


def _mask_record(record: logging.LogRecord) -> None:
    """로그 한 줄을 가린다. 로그 때문에 요청이 실패하지 않게 예외를 내지 않는다."""
    if record.name == "uvicorn.access" and isinstance(record.args, tuple) and len(record.args) == 5:
        # 접속 기록의 출력기는 값 5개를 따로 꺼내 쓰므로 모양을 지킨다.
        # 주소의 ? 뒤는 %20처럼 바뀐 글자 때문에 다 찾을 수 없어서, 가리지 않고 통째로 지운다
        client, method, path, version, status = record.args
        path, _, query = str(path).partition("?")
        path = mask_pii(path).text + ("?[생략]" if query else "")
        record.args = (client, method, path, version, status)
        return
    try:
        # 값을 끼워 넣은 문장을 봐야 "환불 계좌 %s"의 "계좌"와 번호를 함께 볼 수 있다
        masked = mask_pii(record.getMessage())
    except Exception:  # 형식이 틀렸거나 값을 글로 바꿀 수 없을 때
        # 그대로 두면 logging이 오류를 알리며 원래 값을 화면에 찍는다
        record.msg, record.args = "[형식이 잘못된 로그라 내용을 지움]", None
        return
    if masked.counts:
        record.msg, record.args = masked.text, None


def install_log_masking() -> None:
    """이 프로그램의 모든 로그에서 개인정보를 가린다. 여러 번 불러도 한 번만 적용된다.

    왜 여기서 하는지: 로그를 남기는 곳마다 가리게 하면 한 곳만 빠뜨려도 샌다.
    로그 한 줄이 만들어지는 곳은 하나뿐이라, 라이브러리의 로그까지 여기를 지난다.
    """
    inner = logging.getLogRecordFactory()
    if getattr(inner, "masks_pii", False):
        return

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = inner(*args, **kwargs)
        _mask_record(record)
        if record.exc_info and record.exc_info[0]:
            # 오류 글을 미리 만들어 넣으면, 로그 출력기는 새로 만들지 않고 이것을 쓴다
            trace = logging.Formatter().formatException(record.exc_info)
            record.exc_text = mask_pii(trace).text
        return record

    factory.masks_pii = True  # type: ignore[attr-defined]
    logging.setLogRecordFactory(factory)
