"""평가셋(검색기의 시험지)을 읽고, 잘못 적힌 문항이 없는지 검사한다.

한 줄 요약:
    질문과 정답 조문이 적힌 JSONL 파일을 읽어, 형식이 틀린 곳을 줄 번호와 함께 모두 알려 준다.

문항 하나의 모양 (파일에서는 한 줄에 하나):
    {"id": "law-001", "question": "...", "type": "single",
     "answers": [{"law_id": "011357", "article_no": 17, "branch_no": 0}], "note": "정답 이유"}

처리 순서:
    1) parse_question  : 문항 하나를 검사해 EvalQuestion으로 바꾼다
    2) load_questions  : 파일 전체를 읽고, 문항끼리 겹치는 ID와 질문도 찾는다
    3) missing_answers : 정답으로 적은 조문이 실제 청크에 있는지 확인한다

왜 검사하는가:
    시험지가 틀리면 점수도 틀린다. 정답 번호를 잘못 적으면 검색기가 맞혀도 틀렸다고 나온다.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# 종류별로 허용하는 정답 개수 (최소, 최대). None은 "위로는 제한 없음"
ANSWER_COUNTS: dict[str, tuple[int, int | None]] = {
    "single": (1, 1),  # 조문 하나로 답하는 질문
    "multi": (2, None),  # 여러 조문을 함께 봐야 하는 질문
    "out_of_scope": (0, 0),  # 우리 데이터로 답할 수 없어 거절해야 하는 질문
}

_FIELDS = {"id", "question", "type", "answers", "note"}
_ANSWER_FIELDS = {"law_id", "article_no", "branch_no"}
_ID = re.compile(r"[a-z]+-\d{3}")  # law-001
_LAW_ID = re.compile(r"\d{6}")  # 011357


class EvalSetError(ValueError):
    """평가셋에 고칠 곳이 있다는 오류. 메시지에 고칠 곳이 모두 들어 있다."""


@dataclass(frozen=True, order=True)  # order: 정렬할 수 있게 한다
class ArticleKey:
    """조문 하나를 가리키는 열쇠. 청크 ID와 달리 청크 크기를 바꿔도 변하지 않는다."""

    law_id: str
    article_no: int
    branch_no: int  # 제28조의2의 "2". 없으면 0


@dataclass(frozen=True)
class EvalQuestion:
    """검사를 통과한 문항 하나."""

    id: str
    question: str
    type: str
    answers: tuple[ArticleKey, ...]
    note: str


def _check_fields(data: Any, expected: set[str], where: str) -> None:
    """칸 이름이 정확히 맞는지 본다. 오타("anwsers")를 조용히 넘기지 않으려는 것이다."""
    if not isinstance(data, dict):
        raise EvalSetError(f"{where}: {{...}} 모양이어야 합니다")
    if missing := expected - data.keys():
        raise EvalSetError(f"{where}: 빠진 칸 {sorted(missing)}")
    if unknown := data.keys() - expected:
        raise EvalSetError(f"{where}: 모르는 칸 {sorted(unknown)}")


def _parse_answer(data: Any) -> ArticleKey:
    """정답 조문 하나를 검사한다."""
    _check_fields(data, _ANSWER_FIELDS, "정답")
    law_id = data["law_id"]
    # 011357을 숫자로 적으면 앞의 0이 사라져 11357이 된다. 그래서 글자로만 받는다.
    if not isinstance(law_id, str) or not _LAW_ID.fullmatch(law_id):
        raise EvalSetError(f'law_id는 "011357"처럼 따옴표로 싼 숫자 6자리여야 합니다: {law_id!r}')
    for name, minimum in (("article_no", 1), ("branch_no", 0)):
        value = data[name]
        # type(...) is int: 파이썬에서는 True도 정수로 통하므로 isinstance 대신 이렇게 거른다
        if type(value) is not int or value < minimum:
            raise EvalSetError(f"{name}는 {minimum} 이상의 정수여야 합니다: {value!r}")
    return ArticleKey(law_id, data["article_no"], data["branch_no"])


def parse_question(data: Any) -> EvalQuestion:
    """문항 하나를 검사해 EvalQuestion으로 바꾼다. 틀린 곳이 있으면 EvalSetError가 난다."""
    _check_fields(data, _FIELDS, "문항")

    for name in ("id", "question", "type", "note"):
        if not isinstance(data[name], str) or not data[name].strip():
            raise EvalSetError(f"{name}가 비어 있거나 글자가 아닙니다")
    if not _ID.fullmatch(data["id"]):
        raise EvalSetError(f"id는 law-001 같은 모양이어야 합니다: {data['id']!r}")

    kind = data["type"]
    if kind not in ANSWER_COUNTS:
        raise EvalSetError(f"type은 {list(ANSWER_COUNTS)} 중 하나여야 합니다: {kind!r}")

    if not isinstance(data["answers"], list):
        raise EvalSetError("answers는 [...] 모양이어야 합니다")
    answers = tuple(_parse_answer(a) for a in data["answers"])
    if len(set(answers)) != len(answers):
        raise EvalSetError("answers에 같은 조문이 두 번 있습니다")

    low, high = ANSWER_COUNTS[kind]
    if len(answers) < low or (high is not None and len(answers) > high):
        want = f"{low}개" if low == high else f"{low}개 이상"
        raise EvalSetError(f"{kind} 문항의 정답은 {want}여야 합니다: 지금 {len(answers)}개")

    return EvalQuestion(data["id"], data["question"].strip(), kind, answers, data["note"].strip())


def load_questions(path: Path) -> list[EvalQuestion]:
    """평가셋 파일을 읽는다. 틀린 곳이 하나라도 있으면 모두 모아 한 번에 알려 준다.

    왜 첫 오류에서 멈추지 않는가: 사람이 직접 쓰는 파일이라, 한 번에 다 보여 줘야 고치기 편하다.
    """
    questions: list[EvalQuestion] = []
    errors: list[str] = []
    seen: dict[str, int] = {}  # 이미 나온 ID와 질문 → 처음 나온 줄 번호

    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            question = parse_question(json.loads(line))
        except json.JSONDecodeError as e:  # 쉼표나 따옴표를 빠뜨린 경우
            errors.append(f"{number}행: JSON 문법 오류 ({e.msg}, {e.colno}번째 글자)")
            continue
        except EvalSetError as e:
            errors.append(f"{number}행: {e}")
            continue

        # 띄어쓰기와 문장부호만 다른 질문은 같은 질문으로 본다
        same_text = "질문:" + re.sub(r"[\W_]", "", question.question).lower()
        for key, label in ((question.id, "id가"), (same_text, "질문이")):
            if key in seen:
                errors.append(f"{number}행: {label} {seen[key]}행과 겹칩니다 ({question.id})")
            else:
                seen[key] = number
        questions.append(question)

    if errors:
        raise EvalSetError("평가셋에 고칠 곳이 있습니다\n  " + "\n  ".join(errors))
    if not questions:
        raise EvalSetError("평가셋에 문항이 없습니다")
    return questions


def missing_answers(
    questions: Iterable[EvalQuestion], existing: set[ArticleKey]
) -> list[tuple[str, ArticleKey]]:
    """정답으로 적었지만 실제로는 없는 조문을 (문항 ID, 조문)으로 모아 돌려준다.

    삭제된 조문을 적은 경우도 여기서 걸린다. 삭제 조문은 청크로 만들지 않기 때문이다.
    조문이 있는지만 본다. 그 조문이 질문의 옳은 답인지는 사람이 읽고 확인해야 한다.
    """
    return [(q.id, key) for q in questions for key in q.answers if key not in existing]
