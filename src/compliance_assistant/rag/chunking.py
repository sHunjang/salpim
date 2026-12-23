"""법령 본문 JSON을 검색용 조각(청크)으로 바꾼다.

한 줄 요약:
    여러 겹으로 들어 있는 조문(조 → 항 → 호 → 목)을 사람이 읽는 순서의 글로 펼친다.

처리 순서 (묶음 A):
    1) split_revision_tags : 글 한 줄에서 "<개정 2023.3.14>" 같은 개정 표시를 떼어 낸다
    2) flatten_paragraphs  : 항·호·목을 위에서 아래로 훑어 줄 목록으로 만든다
    3) article_text        : 1)과 2)를 합쳐 조문 하나의 본문과 개정 표시를 만든다

처리 순서 (묶음 B):
    4) parse_heading         : "제3장 개인정보의 처리"가 장인지 절인지 알아낸다
    5) parse_effective_dates : 법령 시행일과 다른 날 시행되는 조문의 목록을 읽는다
    6) build_chunks          : 조문을 차례로 훑으며 장·절, 인용 키, 시행일을 붙여 청크로 만든다

처리 순서 (묶음 C):
    7) split_text  : 긴 조문을 항·호 경계에서 나눈다. 조각마다 조문 제목과 상위 항을 다시 붙인다
    8) split_chunk : 나눈 글마다 번호(#1, #2)를 붙여 청크로 만든다

왜 개정 표시를 떼어 내는가:
    뜻과 상관없는 날짜가 본문에 섞이면 검색에 방해가 된다. 버리지는 않고 따로 보관한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date, datetime

from compliance_assistant.ingest.law_collect import as_list

# 날짜 하나: 2023.3.14 (점 뒤에 공백이 있거나 끝에 점이 더 있어도 된다)
_DATE = r"\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.?"

# 개정 표시 전체. 조각별 뜻:
#   <                      여는 꺾쇠
#   (?:(?:개정|신설)\s*)?   "개정"이나 "신설". 맨 끝의 ?는 "없어도 됨" (<2023.3.14>도 잡으려고)
#   날짜(?:,\s*날짜)*       날짜 하나, 그 뒤에 ", 날짜"가 0번 이상 반복
#   >                      닫는 꺾쇠
# 날짜가 꼭 있어야 하므로 "<별표 1>" 같은 본문은 잡히지 않는다.
# (?:...)는 "묶기만 하고 따로 꺼내지는 않기". 그냥 (...)면 findall이 괄호 안쪽만 돌려준다.
_REVISION_TAG = re.compile(rf"<(?:(?:개정|신설)\s*)?{_DATE}(?:,\s*{_DATE})*>")


def split_revision_tags(text: str) -> tuple[str, list[str]]:
    """글에서 개정 표시를 떼어 내고 (깨끗한 글, 떼어 낸 표시 목록)을 돌려준다.

    예) "① 처리자는 알려야 한다. <개정 2023.3.14>"
        → ("① 처리자는 알려야 한다.", ["<개정 2023.3.14>"])
    """
    tags = _REVISION_TAG.findall(text)  # 찾아서 나온 순서대로 모은다
    clean = _REVISION_TAG.sub("", text).strip()  # 같은 자리를 지우고 앞뒤 공백을 정리한다
    return clean, tags


def flatten_paragraphs(paragraphs: dict | list | None) -> list[str]:
    """조문의 "항" 값을 받아 항 → 호 → 목 순서의 줄 목록으로 펼친다.

    들어오는 모양이 세 가지다:
        - list : 항이 여러 개
        - dict : 항 없이 호만 있음 (정의 조문). 이때는 "항내용" 칸이 없다
        - None : 항이 아예 없음 (한 문장짜리 조문)

    as_list가 셋을 모두 list로 맞춰 주므로(None → 빈 list) 아래는 반복문 하나로 끝난다.
    번호(①, 1., 가.)는 내용 글자에 이미 있어서 "항번호" 등을 따로 붙이지 않는다.
    """
    lines: list[str | None] = []
    for paragraph in as_list(paragraphs):
        # .get()은 칸이 없으면 오류 대신 None을 준다. None은 맨 끝에서 한꺼번에 거른다.
        lines.append(paragraph.get("항내용"))
        for item in as_list(paragraph.get("호")):
            lines.append(item.get("호내용"))
            for subitem in as_list(item.get("목")):
                lines.append(subitem.get("목내용"))
    return [line for line in lines if line]  # None과 빈 글자를 뺀다


def article_text(unit: dict) -> tuple[str, list[str]]:
    """조문단위 하나를 받아 (본문 전체, 개정 표시 목록)을 돌려준다.

    본문은 "조문내용"이 첫 줄이고, 그 아래에 항·호·목이 한 줄씩 이어진다.
    줄을 나눠 두면 나중에 긴 조문을 항·호 경계에서 자르기 쉽다.
    """
    lines: list[str] = []
    all_tags: list[str] = []
    for raw in [unit["조문내용"], *flatten_paragraphs(unit.get("항"))]:
        clean, tags = split_revision_tags(raw)
        if clean:  # 표시만 있던 줄은 떼고 나면 비므로 넣지 않는다
            lines.append(clean)
        all_tags.extend(tags)
    # dict의 키는 겹치지 않고 넣은 순서를 지킨다 → "순서를 지키는 중복 제거". set은 순서를 잃는다.
    return "\n".join(lines), list(dict.fromkeys(all_tags))


# ── 묶음 B: 조문 → 청크 ─────────────────────────────────────

# "제3장 개인정보의 처리" → 종류(장/절)를 꺼낸다. "제2장의2" 같은 가지번호도 받는다.
_HEADING = re.compile(r"제\d+(장|절)(?:의\d+)?\s+(.+)")

# "제8조 삭제"처럼 조문 번호 바로 뒤가 "삭제"로 끝나는 것만 삭제 조문이다.
# "제36조(개인정보의 정정ㆍ삭제)"는 제목에 그 단어가 있을 뿐이므로 걸리면 안 된다.
_DELETED_ARTICLE = re.compile(r"제\d+조(?:의\d+)?\s*삭제")

# 시행일 목록의 항목 하나: "제17조의2", "제3조제5항", "제35조제1항 후단"
# 괄호 순서대로 (조 번호)(가지번호)(나머지 = 조문의 어느 부분인지)
_EFFECTIVE_ITEM = re.compile(r"제(\d+)조(?:의(\d+))?\s*((?:제\d+[항호]|본문|단서|전단|후단|각).*)?")


@dataclass(frozen=True)  # frozen: 만든 뒤에 값을 바꿀 수 없다. 실수로 고치는 일을 막는다
class Chunk:
    """검색에 쓰는 조각 하나. 글과 함께 "어느 법 몇 조, 언제 시행"을 들고 다닌다."""

    # "014820:17:2" = 법령ID:조:가지번호 (가지번호가 없으면 0). 긴 조문을 나누면 뒤에 "#1"이 붙는다
    chunk_id: str
    law_id: str
    law_name: str
    article_no: int
    branch_no: int  # 제17조의2의 "2". 없으면 0
    title: str | None  # 조문 제목
    chapter: str | None  # "제3장 ..." 전체 글자
    section: str | None  # "제1절 ..." 전체 글자
    text: str
    revision_tags: tuple[str, ...]
    promulgation_no: str  # 공포번호. 나중에 다른 버전을 추가할 때 버전을 구분한다
    promulgation_date: date
    effective_date: date  # 이 조문의 시행일 (법령 시행일과 다를 수 있다)
    # 조문의 일부만 시행일이 다를 때: (("제5항", date(2026, 7, 21)), ...)
    partial_effective_dates: tuple[tuple[str, date], ...] = ()


def _to_date(text: str) -> date:
    """ "20260911" → 날짜. 글자끼리 비교하지 않으려고 바꾼다. 모양이 다르면 ValueError가 난다."""
    return datetime.strptime(text.strip(), "%Y%m%d").date()


def parse_heading(text: str) -> tuple[str, str] | None:
    """장·절 제목을 읽어 ("장" 또는 "절", 깨끗한 제목)을 돌려준다. 삭제된 장·절이면 None.

    예) "제7장 개인정보 분쟁조정위원회 <개정 2020.2.4>" → ("장", "제7장 개인정보 분쟁조정위원회")
        "제6장 삭제 <2023.3.14>"                        → None
    """
    clean, _ = split_revision_tags(text)
    match = _HEADING.fullmatch(clean)  # fullmatch: 처음부터 끝까지 모두 맞아야 통과
    if match is None:
        raise ValueError(f"장·절 제목의 모양을 알 수 없습니다: {clean[:40]!r}")
    return None if match[2] == "삭제" else (match[1], clean)


def parse_effective_dates(text: str | None) -> dict[tuple[int, int], list[tuple[str, date]]]:
    """법령 시행일과 다른 날 시행되는 조문 목록을 읽는다.

    예) "20260721:제3조제5항,제17조의2"
        → {(3, 0): [("제5항", 7월 21일)], (17, 2): [("", 7월 21일)]}
        빈 글자 ""는 "조문 전체"라는 뜻이다.

    왜 모르는 모양이면 멈추는가: 조용히 넘어가면 시행 전인 조문을 시행 중이라고 답하게 된다.
    """
    result: dict[tuple[int, int], list[tuple[str, date]]] = {}
    current: date | None = None
    for item in (text or "").split(","):
        if not item.strip():
            continue
        if ":" in item:  # 날짜는 맨 앞에 한 번만 나오고, 다음 날짜가 나올 때까지 이어진다
            day, item = item.split(":", 1)
            current = _to_date(day)
        match = _EFFECTIVE_ITEM.fullmatch(item.strip())
        if match is None or current is None:
            raise ValueError(f"조문시행일자문자열의 모양을 알 수 없습니다: {item!r}")
        key = (int(match[1]), int(match[2] or 0))
        result.setdefault(key, []).append((match[3] or "", current))
    return result


# ── 묶음 C: 긴 조문 나누기 ────────────────────────────────────

# 조각 하나의 최대 글자 수. 임시값이다. 임베딩 모델을 정하는 #7에서 다시 조정한다.
MAX_CHARS = 1200

# 줄 맨 앞의 번호로 깊이를 알아낸다. 숫자가 클수록 안쪽이다.
_LINE_LEVELS = [
    (1, re.compile(r"[①-⑳㉑-㉟]")),  # 항
    (2, re.compile(r"\d+(?:의\d+)?\.")),  # 호 (1. 또는 1의2.)
    (3, re.compile(r"[가-힣]\.")),  # 목
]


def line_level(line: str) -> int:
    """줄의 깊이를 돌려준다. 항 1, 호 2, 목 3. 번호가 없으면 0."""
    return next((level for level, pattern in _LINE_LEVELS if pattern.match(line)), 0)


def _group_blocks(lines: list[str]) -> list[list[str]]:
    """함께 있어야 뜻이 통하는 줄끼리 묶는다. 항이 있으면 항마다, 없으면 호마다 한 묶음이다."""
    if not lines:
        return []
    top = min(line_level(line) for line in lines)  # 이 조문에서 가장 바깥쪽 깊이
    blocks: list[list[str]] = []
    for line in lines:
        if line_level(line) == top or not blocks:
            blocks.append([line])
        else:
            blocks[-1].append(line)
    return blocks


def split_text(text: str, max_chars: int) -> list[str]:
    """긴 조문을 max_chars 이하의 조각으로 나눈다. 짧으면 그대로 1개를 돌려준다.

    순서:
        1) 첫 줄(조문 제목)은 떼어 두고, 나머지를 항 단위로 묶는다
        2) 지금 조각에 항이 통째로 들어가면 넣고, 안 들어가면 새 조각을 연다
        3) 항 하나가 조각 하나보다 크면 호·목 단위로 나눈다

    왜 제목과 상위 항을 다시 붙이는가:
        "8. 기록을 남기지 않은 자"만 떨어져 나오면 무슨 벌을 받는지 알 수 없다.
        그래서 "제75조(과태료)"와 "② 다음 각 호의 자에게는 ..."를 조각마다 앞에 붙인다.

    한 줄이 혼자서도 max_chars를 넘으면 그대로 둔다. 문장 중간을 자르면 뜻이 바뀔 수 있다.
    """
    if len(text) <= max_chars:
        return [text]

    head, *rest = text.split("\n")
    pieces: list[str] = []
    current = [head]

    def fits(lines: list[str]) -> bool:
        return len("\n".join(lines)) <= max_chars

    def close() -> None:
        """지금 조각을 마무리하고, 제목만 있는 새 조각을 연다. 제목뿐이면 마무리하지 않는다."""
        nonlocal current  # 바깥 함수의 current를 바꾸겠다는 뜻
        if len(current) > 1:
            pieces.append("\n".join(current))
        current = [head]

    for block in _group_blocks(rest):
        if fits([*current, *block]):  # 지금 조각에 통째로 들어간다
            current.extend(block)
            continue
        close()
        if fits([head, *block]):  # 새 조각에는 통째로 들어간다
            current.extend(block)
            continue

        # 항 하나가 너무 크다 → 한 줄씩 넣는다. parents에는 지금 줄의 상위 줄을 기억한다.
        parents: list[str] = []
        for line in block:
            while parents and line_level(parents[-1]) >= line_level(line):
                parents.pop()  # 같은 깊이거나 더 안쪽이면 상위가 아니므로 뺀다
            if not fits([*current, line]):
                close()
                current.extend(parents)
            current.append(line)
            parents.append(line)
    close()
    return pieces or [text]  # 제목 한 줄이 전부인 긴 조문이면 나눌 곳이 없다


def split_chunk(chunk: Chunk, max_chars: int = MAX_CHARS) -> list[Chunk]:
    """청크의 글이 길면 나누고 ID 뒤에 #순번을 붙인다. 짧으면 그대로 돌려준다.

    법령ID, 조, 가지번호는 모든 조각이 그대로 가진다. 어느 조각이 검색되어도 같은 조문으로
    인용하기 위해서다. 일부만 다른 시행일도 놓치지 않도록 모든 조각에 남긴다.
    """
    pieces = split_text(chunk.text, max_chars)
    if len(pieces) == 1:
        return [chunk]
    # replace: 나머지 값은 그대로 두고 적은 것만 바꾼 새 청크를 만든다
    return [
        replace(chunk, chunk_id=f"{chunk.chunk_id}#{n}", text=piece)
        for n, piece in enumerate(pieces, start=1)
    ]


def build_chunks(data: dict, max_chars: int = MAX_CHARS) -> list[Chunk]:
    """법령 본문 JSON 하나를 받아 조문마다 청크를 만든다. 긴 조문은 여러 개로 나눈다.

    순서:
        1) 법령 이름, 공포번호, 시행일을 읽는다
        2) 조문단위를 위에서 아래로 훑는다
           - 장·절 제목이면 "지금 여기"로 기억만 한다
           - 삭제된 조문이면 건너뛴다
           - 조문이면 기억해 둔 장·절과 시행일을 붙여 청크로 만든다

    왜 "조문시행일자" 칸을 쓰지 않는가: 세 법령에서 모두 법령 시행일과 같은 값만 들어 있었다.
    따로 시행되는 조문은 기본정보의 "조문시행일자문자열"에만 적혀 있다.
    """
    info = data["법령"]["기본정보"]
    law_id = info["법령ID"]
    law_effective = _to_date(info["시행일자"])
    exceptions = parse_effective_dates(info.get("조문시행일자문자열"))

    chunks: list[Chunk] = []
    chapter: str | None = None
    section: str | None = None
    seen: set[tuple[int, int]] = set()

    for unit in as_list(data["법령"]["조문"]["조문단위"]):
        if unit["조문여부"] == "전문":  # 장·절 제목
            heading = parse_heading(unit["조문내용"])
            if heading is None:  # 삭제된 장에는 조문이 없으므로 앞의 장을 그대로 둔다
                continue
            kind, name = heading
            if kind == "장":
                chapter, section = name, None  # 장이 바뀌면 앞 장의 절은 끝난 것이다
            else:
                section = name
            continue

        key = (int(unit["조문번호"]), int(unit.get("조문가지번호") or 0))
        seen.add(key)
        text, tags = article_text(unit)
        if _DELETED_ARTICLE.fullmatch(text):
            continue

        # 시행일이 다른 것을 "조문 전체"와 "일부"로 나눈다
        items = exceptions.get(key, [])
        whole = [day for part, day in items if not part]
        partial = tuple((part, day) for part, day in items if part)

        chunk = Chunk(
            chunk_id=f"{law_id}:{key[0]}:{key[1]}",
            law_id=law_id,
            law_name=info["법령명_한글"],
            article_no=key[0],
            branch_no=key[1],
            title=unit.get("조문제목"),
            chapter=chapter,
            section=section,
            text=text,
            revision_tags=tuple(tags),
            promulgation_no=info["공포번호"],
            promulgation_date=_to_date(info["공포일자"]),
            effective_date=whole[0] if whole else law_effective,
            partial_effective_dates=partial,
        )
        chunks.extend(split_chunk(chunk, max_chars))

    # 시행일 목록에 있는 조문이 본문에 없으면, 번호를 잘못 읽었다는 뜻이다
    if missing := exceptions.keys() - seen:
        raise ValueError(f"시행일이 따로 적힌 조문을 본문에서 찾지 못했습니다: {sorted(missing)}")
    return chunks
