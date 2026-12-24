"""개인정보 처리방침에 법이 정한 항목이 있는지 찾는다. LLM을 쓰지 않는다.

한 줄 요약:
    문서를 문장으로 나누고, 항목마다 (1) 제목 아래에 내용이 있는지 (2) 그 내용을 말하는
    문장이 있는지를 본다. 찾은 문장을 함께 돌려주어 사람이 확인할 수 있게 한다.

왜 제목만으로 "찾음"이라고 하지 않는지:
    목차에는 제목이 다 있다. 제목 바로 아래가 또 다른 제목이면 내용이 없는 것으로 본다.

한계: 표현이 다르면 놓치고, 적힌 내용이 충분한지는 판단하지 못한다. 법 위반 여부가 아니다.
"""

from __future__ import annotations

import re
import tomllib
import unicodedata
from dataclasses import dataclass
from functools import cache
from pathlib import Path

CHECKLIST = Path(__file__).parents[3] / "config" / "checklists" / "privacy_policy.toml"
FOUND, MISSING, MANUAL = "found", "missing", "check"
NOTICE = (
    "정해진 규칙으로 찾은 결과입니다. 표현이 다르면 놓칠 수 있고, 법 위반 여부를 뜻하지 않습니다."
)

_CONTACT = re.compile(
    r"(?<!\d)0\d{1,2}\s?[-.)]?\s?\d{3,4}\s?[-.]?\s?\d{4}(?!\d)|(?<!\d)1\d{3}[-\s]?\d{4}(?!\d)"
    r"|[\w.+-]{1,64}@[\w-]{1,64}\.\w"
)
# "제1조", "2.", "가.", "Q1."처럼 번호가 붙은 줄
_NUMBERED = re.compile(r"[\W_]*(제\s*\d+\s*조|\d+\s*[.)]|[가-하]\.|Q)")
_SENTENCE_END = re.compile(r"(?<=[다요]\.)\s+")
# 점검 항목은 아니지만 처리방침에 흔한 제목. 앞 제목의 "내용"으로 잘못 세지 않게 한다
_OTHER_HEADING = re.compile(r"목차|안전성|수집.{0,6}항목|방침.{0,6}변경|부칙|시행일|권익침해")
_HEADING_MAX = 45  # 이보다 길면 제목으로 보지 않는다
_LINE_MAX = 1000  # 이보다 긴 줄은 자른다. 아주 긴 줄에서 검사가 느려지지 않게 한다
_CONTACT_LINES = 6  # 책임자를 적은 줄부터 몇 줄 안에 연락처가 있어야 하는지


@dataclass(frozen=True)
class Rule:
    ref: str
    name: str
    optional: bool = False
    contact: bool = False
    manual: str = ""
    heading: re.Pattern | None = None
    body: re.Pattern | None = None
    reject: re.Pattern | None = None


@dataclass(frozen=True)
class Item:
    article: str  # 제30조 제1항 제3호의2
    name: str
    status: str
    line: int | None = None  # 찾은 문장의 자리
    note: str = ""


@dataclass(frozen=True)
class PolicyReport:
    lines: list[str]
    items: list[Item]


@cache
def load_rules() -> list[Rule]:
    raw = tomllib.loads(CHECKLIST.read_text(encoding="utf-8"))["item"]
    patterns = ("heading", "body", "reject")
    return [
        Rule(**{k: (re.compile(v) if v else None) if k in patterns else v for k, v in r.items()})
        for r in raw
    ]


def split_lines(text: str) -> list[str]:
    """줄로 나누고, 한 줄에 이어 쓴 글은 문장으로 더 나눈다."""
    text = unicodedata.normalize("NFC", text)
    parts = (s.strip() for line in text.splitlines() for s in _SENTENCE_END.split(line))
    # 글자가 없는 줄(구분선 "---", 표의 "|---|")은 내용으로 잘못 세지 않게 버린다
    return [
        s[i : i + _LINE_MAX]
        for s in parts
        if re.search(r"\w", s.replace("_", ""))
        for i in range(0, len(s), _LINE_MAX)
    ]


def check_policy(text: str) -> PolicyReport:
    lines, rules = split_lines(text), load_rules()
    headings = [_is_heading(line, rules) for line in lines]
    return PolicyReport(lines, [_check(rule, lines, headings) for rule in rules])


def _is_heading(line: str, rules: list[Rule]) -> bool:
    if len(line) > _HEADING_MAX or re.search(r"[다요]\.?$|[:：]\s*\S", line):
        return False
    return bool(_OTHER_HEADING.search(line)) or any(
        r.heading and r.heading.search(line) for r in rules
    )


def _find(rule: Rule, lines: list[str], headings: list[bool]) -> int | None:
    for i, line in enumerate(lines):
        if headings[i]:
            # 번호 붙은 제목 아래의 번호 없는 줄은 제목처럼 짧아도 내용이다
            # (예: "3. 파기 방법" 아래의 "복구할 수 없게 삭제 후 파기")
            has_body = i + 1 < len(lines) and (
                not headings[i + 1]
                or bool(_NUMBERED.match(line) and not _NUMBERED.match(lines[i + 1]))
            )
            if rule.heading and rule.heading.search(line) and has_body:
                return i + 1
            continue
        # "보유 기간: 탈퇴할 때까지"처럼 한 줄에 제목과 내용을 적은 것
        label = re.match(r"([^:：]{1,45})[:：]\s*\S", line)
        if label and rule.heading and rule.heading.search(label[1]):
            return i
        if rule.body and rule.body.search(line) and not (rule.reject and rule.reject.search(line)):
            return i
    return None


def _check(rule: Rule, lines: list[str], headings: list[bool]) -> Item:
    number, _, branch = rule.ref.partition("의")
    article = f"제30조 제1항 제{number}호" + (f"의{branch}" if branch else "")
    if rule.manual:
        return Item(article, rule.name, MANUAL, note=rule.manual)
    if rule.contact:
        return _check_contact(rule, article, lines)
    if (at := _find(rule, lines, headings)) is not None:
        return Item(article, rule.name, FOUND, at)
    if rule.optional:
        return Item(article, rule.name, MANUAL, note="해당할 때만 적는 항목")
    return Item(article, rule.name, MISSING)


def _check_contact(rule: Rule, article: str, lines: list[str]) -> Item:
    mentioned = None
    for i, line in enumerate(lines):
        if not rule.body.search(line) or (rule.reject and rule.reject.search(line)):
            continue
        for j in range(i, min(i + _CONTACT_LINES, len(lines))):
            if _CONTACT.search(lines[j]):
                return Item(article, rule.name, FOUND, j)
        mentioned = i if mentioned is None else mentioned
    if mentioned is None:
        return Item(article, rule.name, MISSING)
    return Item(article, rule.name, MANUAL, mentioned, "담당자는 있지만 연락처를 못 찾았습니다.")
