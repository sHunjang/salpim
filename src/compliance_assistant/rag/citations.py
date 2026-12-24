"""답변의 조문 인용과 숫자가 근거 조문에 실제로 있는지 검사한다.

한 줄 요약:
    LLM이 쓴 답에서 "제34조 제1항" 같은 인용과 "3천만원" 같은 숫자를 뽑아 근거 조문과 맞춰 본다.

처리 순서:
    1) Evidence        : 근거 조문을 조 → 항 → 호로 나눠 찾아보기 쉽게 만든다
    2) find_citations  : 답변의 여러 표기(제34조 ①항, 제 34 조 제 1 항)를 한 모양으로 읽는다
    3) find_quantities : 금액, 기간, 배수, 인원을 숫자로 바꾼다 (3천만원 = 3,000만원)
    4) check_answer    : 둘 다 근거에 있는지 판정한다

왜 LLM에게 검사를 맡기지 않는가:
    같은 LLM은 같은 착각을 할 수 있다. 번호와 숫자가 "있다/없다"는 코드가 정확하고 설명도 쉽다.

잡지 못하는 것:
    빠뜨린 의무, 두 조항을 섞은 설명, 실재하지만 내용이 다른 조문의 인용.
    그래서 "문제 없음"은 답이 맞다는 뜻이 아니다. 화면에는 조문 원문을 함께 보여 줘야 한다.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace

CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"

# 판정 이름. 앞의 둘만 정상이다
OK = "정상"
MENTIONED = "근거에서 언급"  # 근거 조문이 "법 제32조에 따라"처럼 가리키는 조문
NO_PART = "없는 항·호"  # 조는 근거에 있는데 그런 항이나 호가 없다
NOT_GIVEN = "근거로 주지 않은 조문"  # 법에는 있지만 모델이 읽은 적이 없다
NO_ARTICLE = "없는 조문"
UNNUMBERED = "조 번호 없음"  # "제3항"이라고만 적었다

type ArticleId = tuple[str, int, int]  # (법령ID, 조, 가지번호)


@dataclass(frozen=True)
class Citation:
    """답변에 나온 인용 하나. 적지 않은 부분은 None이다."""

    article: int | None
    branch: int = 0
    paragraph: int | None = None
    item: int | None = None
    law_hint: str = ""  # 바로 앞에 적힌 법 이름의 끝부분 (시행령, 보호법, 기본법, 법)

    def __str__(self) -> str:
        text = f"제{self.article}조" if self.article else ""
        text += f"의{self.branch}" if self.branch else ""
        text += f"제{self.paragraph}항" if self.paragraph else ""
        return text + (f"제{self.item}호" if self.item else "")


@dataclass(frozen=True)
class Quantity:
    """단위가 붙은 숫자. text는 답변에 적힌 그대로다."""

    value: float
    unit: str
    text: str = field(compare=False)  # 3천만원과 3,000만원을 같은 값으로 보려고 비교에서 뺀다


@dataclass(frozen=True)
class Report:
    """검사 결과."""

    citations: list[tuple[Citation, str]]
    missing_quantities: list[Quantity]  # 근거 어디에도 없는 숫자
    misplaced_quantities: list[Quantity]  # 근거에는 있지만 인용한 항에는 없는 금액·배수

    @property
    def bad_citations(self) -> list[tuple[Citation, str]]:
        return [(c, s) for c, s in self.citations if s not in (OK, MENTIONED)]

    @property
    def problems(self) -> list[str]:
        """사람이 읽을 문제 목록. 빈 목록은 "이 검사로 찾은 문제가 없다"는 뜻일 뿐이다."""
        found = [f"{c or '인용'}: {status}" for c, status in self.bad_citations]
        found += [f"{q.text}: 근거에 없는 숫자" for q in self.missing_quantities]
        found += [f"{q.text}: 인용한 항에 없는 숫자" for q in self.misplaced_quantities]
        return found if self.citations else [*found, "인용한 조문이 없음"]


class Evidence:
    """조문 묶음을 (조 → 항 → 호)로 나눠 둔 찾아보기 표. 항이 없는 조문의 항 번호는 None이다."""

    def __init__(self, rows: Iterable[Mapping]) -> None:
        self.names: dict[ArticleId, str] = {}
        self.parts: dict[ArticleId, dict[int | None, set[int]]] = {}
        self.texts: dict[ArticleId, dict[int | None, str]] = {}
        for row in rows:
            key = (row["law_id"], row["article_no"], row["branch_no"])
            self.names[key] = row["law_name"]
            self._read(key, row["text"])
        self.all_text = "\n".join(t for parts in self.texts.values() for t in parts.values())
        self.quantities = set(find_quantities(self.all_text))

    def _read(self, key: ArticleId, text: str) -> None:
        # 긴 조문은 여러 조각으로 나뉘어 있어서, 같은 조문이면 앞 조각에 이어 붙인다
        parts = self.parts.setdefault(key, {})
        texts = self.texts.setdefault(key, {})
        paragraph = None
        # 제목의 "제34조"는 지운다. 남겨 두면 조문이 스스로를 "언급"한 것으로 세게 된다
        text = re.sub(r"^제\d+조(?:의\d+)?", "", text)
        for line in text.splitlines():
            line = line.strip()
            if line[:1] in CIRCLED and line:
                paragraph = CIRCLED.index(line[0]) + 1
                if line[1:].strip() == "삭제":  # 삭제된 항은 없는 항으로 본다
                    continue
                parts.setdefault(paragraph, set())
            elif m := re.match(r"(\d+)(?:의\d+)?\.\s*(.*)", line):
                if m[2].strip() != "삭제":
                    parts.setdefault(paragraph, set()).add(int(m[1]))
            texts[paragraph] = texts.get(paragraph, "") + line + "\n"

    def candidates(self, c: Citation) -> list[ArticleId]:
        """번호가 같은 조문들. 법과 시행령에 같은 번호가 있을 수 있어 여러 개일 수 있다."""
        return [
            key
            for key, name in self.names.items()
            if key[1:] == (c.article, c.branch) and _law_matches(c.law_hint, name)
        ]

    def has(self, key: ArticleId, c: Citation) -> bool:
        parts = self.parts[key]
        if c.paragraph is not None:
            return c.paragraph in parts and (c.item is None or c.item in parts[c.paragraph])
        # 항을 빼고 "제2조 제4호"라고 적으면, 어느 항에든 그 호가 있으면 인정한다
        return c.item is None or any(c.item in items for items in parts.values())


def _law_matches(hint: str, law_name: str) -> bool:
    if not hint:
        return True
    is_decree = law_name.endswith("시행령")
    if hint == "시행령":
        return is_decree
    return not is_decree and law_name.endswith(hint)


_TOKEN = re.compile(
    r"제\s*(?P<art>\d+)\s*조(?!\s*원)(?:\s*의\s*(?P<branch>\d+)(?!\s*(?:가지|개|배|\d)))?"
    r"|(?:제\s*)?(?P<para>\d+)\s*항(?!목)"
    # ①, ①항, 그리고 "①1", "①항 1, 2, 3호"처럼 뒤에 호 번호만 이어 적은 것
    rf"|(?P<circled>[{CIRCLED}])(?:\s*항)?(?P<items>\s*\d+(?:\s*[,~]\s*\d+)*(?=\s*[호)\],]))?"
    r"|(?:제\s*)?(?P<item>\d+)\s*호"
)
_LAW = re.compile(r"(시행령|보호법|기본법|법)[」』\s]*$")


def find_citations(text: str) -> list[Citation]:
    """답변의 인용을 나온 순서대로 뽑는다.

    "제34조 제1항, 제2항"의 제2항처럼 조를 생략한 인용은 바로 앞의 조에 붙인다.
    앞에 조가 없으면 뒤에 처음 나오는 조에 붙이고, 그것도 없으면 조 번호 없이 남긴다.
    """
    text = unicodedata.normalize("NFC", text)
    found: list[Citation] = []

    def add(**part: int) -> None:
        last = found[-1] if found else Citation(None)
        level = "paragraph" if "paragraph" in part else "item"
        base = replace(last, paragraph=None, item=None) if level == "paragraph" else last
        # 방금 나온 "제34조"에 항이 이어지면 새 인용이 아니라 같은 인용이 자세해진 것이다
        grows = getattr(last, level) is None and last.item is None and found
        new = replace(base, **part)
        if grows:
            found[-1] = new
        else:
            found.append(new)

    for m in _TOKEN.finditer(text):
        if m["art"]:
            law = _LAW.search(text[: m.start()])
            found.append(
                Citation(int(m["art"]), int(m["branch"] or 0), law_hint=law[1] if law else "")
            )
        elif m["para"]:
            add(paragraph=int(m["para"]))
        elif m["circled"]:
            add(paragraph=CIRCLED.index(m["circled"]) + 1)
            for number in re.findall(r"\d+", m["items"] or ""):
                add(item=int(number))
        else:
            add(item=int(m["item"]))

    first = next((c for c in found if c.article), None)
    if first:
        found = [
            c if c.article else replace(first, paragraph=c.paragraph, item=c.item) for c in found
        ]
    return list(dict.fromkeys(found))  # 같은 인용은 한 번만


_SCALE = {"조": 10**12, "억": 10**8, "만": 10**4, "천": 1000, "백": 100, "십": 10, "": 1}
_NUMBER = r"\d[\d,]*(?:\.\d+)?\s*(?:조|억|[십백천]?만|[십백천])?"
_QUANTITY = re.compile(
    rf"(?<![\d.])(?P<num>{_NUMBER}(?:\s*{_NUMBER})*)\s*"
    r"(?P<unit>원|개월|년(?!도)|일(?!반)|시간|배(?!송|포)|세(?!부)|명(?!령)|퍼센트|%)"
)


def find_quantities(text: str) -> list[Quantity]:
    """단위가 붙은 숫자를 뽑는다. "삼천만원"처럼 한글로만 쓴 숫자는 읽지 못한다."""
    result = []
    for m in _QUANTITY.finditer(unicodedata.normalize("NFC", text)):
        value = 0.0
        for number, scale in re.findall(
            r"(\d[\d,]*(?:\.\d+)?)\s*(조|억|[십백천]?만|[십백천])?", m["num"]
        ):
            size = 1
            for letter in scale:  # "천만"은 천 × 만
                size *= _SCALE[letter]
            value += float(number.replace(",", "")) * size
        unit = "%" if m["unit"] == "퍼센트" else m["unit"]
        result.append(Quantity(value, unit, " ".join(m[0].split())))
    return result


def check_citation(c: Citation, evidence: Evidence, corpus: Evidence | None = None) -> str:
    """인용 하나를 판정한다. corpus(전체 법령)가 있으면 "없는 조문"과 "주지 않은 조문"을 나눈다."""
    if c.article is None:
        return UNNUMBERED
    if keys := evidence.candidates(c):
        return OK if any(evidence.has(key, c) for key in keys) else NO_PART
    name = f"제{c.article}조" + (f"의{c.branch}" if c.branch else "")
    # 뒤에 "의2"가 붙으면 다른 조문이다. 제39조를 찾을 때 제39조의2에 걸리지 않게 한다
    if re.search(name + r"(?!의\d)", evidence.all_text):
        return MENTIONED
    if corpus and any(corpus.has(key, c) for key in corpus.candidates(c)):
        return NOT_GIVEN
    return NO_ARTICLE


def check_answer(
    answer: str, evidence: Evidence, question: str = "", corpus: Evidence | None = None
) -> Report:
    """답변 하나를 검사한다. 질문에 나온 숫자를 되풀이한 것은 문제로 보지 않는다."""
    citations = [(c, check_citation(c, evidence, corpus)) for c in find_citations(answer)]
    quantities = list(dict.fromkeys(find_quantities(answer)))
    allowed = evidence.quantities | set(find_quantities(question))
    missing = [q for q in quantities if q not in allowed]

    # 과태료처럼 항마다 금액이 다른 조문이 있다. 인용한 항의 글에 그 금액이 있는지도 본다
    cited_text = ""
    for c, status in citations:
        for key in evidence.candidates(c) if status == OK else []:
            texts = evidence.texts[key]
            wanted = texts.values() if c.paragraph is None else [texts.get(c.paragraph, "")]
            cited_text += "\n".join(wanted) + "\n"
    cited = set(find_quantities(cited_text))
    misplaced = [
        q
        for q in quantities
        if cited_text and q.unit in ("원", "배") and q in evidence.quantities and q not in cited
    ]
    return Report(citations, missing, misplaced)
