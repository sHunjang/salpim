"""학습 문장을 읽고, 검사하고, 묶음(학습/검증)으로 나눈다.

한 줄 요약:
    사람이 읽기 쉬운 문장 파일을 받아, 문제가 있으면 모두 알려 주고, 없으면 학습용 형식으로 바꾼다.

원본 파일의 모양 (라벨별로 모아 적는다. *는 다른 라벨과 헷갈리기 쉬운 어려운 문장):
    [retention]
    회원 정보는 탈퇴하실 때까지 보관합니다.
    *쿠키에 담긴 로그인 정보의 유효 기간은 14일입니다.

처리 순서:
    1) parse_source  : 파일을 문장 목록으로 바꾼다
    2) clean_text    : 눈에 안 보이는 차이(공백, 글자 조합 방식)를 없앤다
    3) find_problems : 개수, 길이, 중복, 개인정보, 평가셋과 겹침을 검사한다
    4) split         : 비슷한 문장끼리 같은 묶음에 넣으면서 나눈다
    5) to_chat       : 모델에 넣을 대화 형식으로 바꾼다

왜 나누기 전에 비슷한 문장을 묶는가:
    거의 같은 문장이 학습과 검증에 하나씩 들어가면, 모델이 외운 것을 실력으로 착각한다(누수).
"""

from __future__ import annotations

import random
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

MIN_CHARS, MAX_CHARS = 5, 300
NEAR_DUPLICATE = 0.8  # 이 이상 비슷하면 사실상 같은 문장으로 보고 고치게 한다
SAME_GROUP = 0.4  # 이 이상 비슷하면 반드시 같은 묶음에 넣는다

_HEADER = re.compile(r"\[(\w+)\]")
# 실제 개인정보처럼 보이는 모양. 0으로만 채운 가짜 번호와 example.com은 아래에서 봐준다
_PRIVATE = {
    "전화번호": re.compile(r"\d{2,3}-\d{3,4}-\d{4}"),
    "주민등록번호": re.compile(r"\d{6}-\d{7}"),
    "이메일": re.compile(r"[\w.+-]+@[A-Za-z0-9.-]+"),  # 뒤에 붙은 조사는 빼고 읽는다
    "회사 이름": re.compile(r"\(주\)|㈜|주식회사"),
}


@dataclass(frozen=True)
class Example:
    """학습 문장 하나."""

    id: str
    text: str
    label: str
    hard: bool  # 일부러 헷갈리게 쓴 문장인지


def clean_text(text: str) -> str:
    """겉모습은 같은데 컴퓨터에는 다르게 보이는 차이를 없앤다.

    NFC: "가"를 한 글자로 적는 방식과 ㄱ+ㅏ로 적는 방식을 하나로 맞춘다 (macOS에서 자주 섞인다).
    """
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def parse_source(source: str, prefix: str) -> list[Example]:
    """원본 파일의 글을 Example 목록으로 바꾼다. 라벨 없이 시작하는 문장이 있으면 멈춘다."""
    examples: list[Example] = []
    label = None
    for number, raw in enumerate(source.splitlines(), start=1):
        line = clean_text(raw)
        if not line:
            continue
        if header := _HEADER.fullmatch(line):
            label = header[1]
            continue
        if label is None:
            raise ValueError(f"{number}번째 줄: 문장 앞에 [라벨]이 없습니다")
        hard = line.startswith("*")
        text = line.removeprefix("*").strip()
        examples.append(Example(f"{prefix}-{len(examples) + 1:03d}", text, label, hard))
    return examples


def similarity(a: str, b: str) -> float:
    """두 문장이 글자로 얼마나 겹치는지 0~1로 잰다 (두 글자씩 끊은 조각의 자카드 유사도).

    말을 완전히 바꾼 문장은 찾지 못한다. 대신 빠르고, 왜 걸렸는지 눈으로 확인할 수 있다.
    """
    x, y = pieces(a), pieces(b)
    return len(x & y) / len(x | y) if x | y else 0.0


def pieces(text: str) -> set[str]:
    """글을 두 글자씩 끊은 조각 모음. 띄어쓰기와 문장부호는 무시한다."""
    letters = re.sub(r"\W", "", text)
    return {letters[i : i + 2] for i in range(len(letters) - 1)}


def private_hits(text: str) -> list[str]:
    """실제 개인정보나 회사 이름처럼 보이는 것의 종류를 돌려준다."""
    hits = []
    for name, pattern in _PRIVATE.items():
        for found in pattern.findall(text):
            fake_number = name == "전화번호" and set(found.split("-", 1)[1]) <= {"0", "-"}
            if not (fake_number or found.endswith("@example.com")):
                hits.append(name)
    return hits


def find_problems(
    examples: Sequence[Example],
    labels: Iterable[str],
    per_label: int,
    eval_questions: Iterable[str] = (),
) -> list[str]:
    """고쳐야 할 점을 모두 모아 돌려준다. 빈 목록이면 통과다."""
    problems = []
    counts = Counter(e.label for e in examples)
    for label in sorted(set(labels) | set(counts)):
        if label not in set(labels):
            problems.append(f"모르는 라벨: {label}")
        elif counts[label] != per_label:
            problems.append(f"{label}: {counts[label]}개 (정한 개수 {per_label}개)")
    for e in examples:
        if not MIN_CHARS <= len(e.text) <= MAX_CHARS:
            problems.append(f"{e.id}: 길이 {len(e.text)}자")
        problems += [f"{e.id}: {hit}처럼 보이는 글자" for hit in private_hits(e.text)]
    for i, a in enumerate(examples):
        for b in examples[i + 1 :]:
            if similarity(a.text, b.text) >= NEAR_DUPLICATE:
                problems.append(f"{a.id}, {b.id}: 거의 같은 문장 ({a.label}/{b.label})")
    for question in eval_questions:
        for e in examples:
            if similarity(clean_text(question), e.text) >= SAME_GROUP:
                problems.append(f"{e.id}: 평가셋 질문과 비슷함")
    return problems


def split(
    examples: Sequence[Example], ratios: Mapping[str, float], seed: int = 42
) -> dict[str, list[Example]]:
    """라벨마다 같은 비율로 나누되, 비슷한 문장은 반드시 같은 묶음에 넣는다.

    1) SAME_GROUP 이상 비슷한 문장을 한 무리로 묶는다 (a~b, b~c면 a, b, c가 한 무리)
    2) 무리를 섞고, 큰 무리부터 "정한 개수에서 가장 많이 모자란 묶음"에 넣는다
    묶음의 이름과 비율은 ratios로 정한다 (예: {"train": 0.8, "valid": 0.2}).
    seed를 고정해서 몇 번을 돌려도 같은 결과가 나온다.
    """
    group = list(range(len(examples)))  # group[i]: i번 문장이 속한 무리의 대표 번호
    for i, a in enumerate(examples):
        for j in range(i + 1, len(examples)):
            if group[i] != group[j] and similarity(a.text, examples[j].text) >= SAME_GROUP:
                old, new = group[j], group[i]
                group = [new if g == old else g for g in group]
    members: dict[int, list[Example]] = defaultdict(list)
    for example, g in zip(examples, group, strict=True):
        members[g].append(example)

    totals = Counter(e.label for e in examples)
    room = {s: {label: n * ratios[s] for label, n in totals.items()} for s in ratios}
    result: dict[str, list[Example]] = {s: [] for s in ratios}
    groups = list(members.values())
    random.Random(seed).shuffle(groups)
    # 큰 무리를 먼저 넣고, 크기가 같으면 어려운 문장부터 넣는다.
    # 자리가 많을 때 어려운 문장을 넣어야 묶음마다 고루 퍼진다
    for items in sorted(groups, key=lambda g: (len(g), any(e.hard for e in g)), reverse=True):
        # 남은 자리를 비율로 나누어 비교한다. 그냥 비교하면 늘 가장 큰 train부터 찬다
        best = max(ratios, key=lambda s: sum(room[s][e.label] / ratios[s] for e in items))
        result[best] += items
        for e in items:
            room[best][e.label] -= 1
    return {s: sorted(items, key=lambda e: e.id) for s, items in result.items()}


def to_chat(example: Example, system: str) -> dict:
    """mlx-lm이 읽는 대화 형식으로 바꾼다. 답은 라벨 한 단어뿐이다."""
    return {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": example.text},
            {"role": "assistant", "content": example.label},
        ]
    }
