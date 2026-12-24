"""evalset.py 테스트.

한 줄 요약:
    올바른 문항은 통과하고, 사람이 직접 쓰다가 하기 쉬운 실수는 모두 걸리는지 확인한다.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from compliance_assistant.rag.evalset import (
    ArticleKey,
    EvalSetError,
    load_questions,
    missing_answers,
    parse_question,
)
from compliance_assistant.training.dataset import SAME_GROUP, similarity


def _answer(article_no: Any = 17, branch_no: Any = 0, law_id: Any = "011357") -> dict:
    """정답 조문 하나. 틀린 값도 일부러 넣어 보므로 Any(아무 값이나)로 받는다."""
    return {"law_id": law_id, "article_no": article_no, "branch_no": branch_no}


def _question(**changes) -> dict:
    """올바른 문항 하나를 만들고, 테스트마다 필요한 칸만 바꾼다."""
    base = {
        "id": "law-001",
        "question": "기록을 넘기려면 무엇이 필요한가요?",
        "type": "single",
        "answers": [_answer()],
        "note": "시험용",
    }
    return {**base, **changes}


def _write(path, *rows):
    """문항들을 JSONL 파일로 쓴다. 글자를 주면 그대로 한 줄로 쓴다."""
    lines = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in rows]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


# ── 문항 하나 ──────────────────────────────────────────────


@pytest.mark.parametrize(
    ("kind", "answers"),
    [
        ("single", [_answer()]),
        ("multi", [_answer(17), _answer(28, 2)]),
        ("out_of_scope", []),
    ],
)
def test_valid_question_of_each_type(kind, answers):
    """세 종류의 올바른 문항이 통과하고, 정답이 조문 열쇠로 바뀐다."""
    q = parse_question(_question(type=kind, answers=answers))
    assert q.type == kind
    assert q.answers == tuple(ArticleKey(**a) for a in answers)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"id": "1번"}, "law-001"),
        ({"question": "  "}, "question"),
        ({"note": ""}, "note"),
        ({"type": "easy"}, "type"),
        ({"answers": []}, "1개"),  # single인데 정답이 없다
        ({"answers": [_answer(1), _answer(2)]}, "1개"),  # single인데 정답이 둘이다
        ({"type": "multi"}, "2개 이상"),  # multi인데 정답이 하나다
        ({"type": "out_of_scope"}, "0개"),  # 거절할 질문인데 정답이 있다
        ({"type": "multi", "answers": [_answer(), _answer()]}, "두 번"),
        ({"answers": _answer()}, "answers"),  # 대괄호를 빠뜨렸다
        ({"answers": [_answer(law_id=11357)]}, "따옴표"),  # 숫자로 적어 앞의 0이 사라졌다
        ({"answers": [_answer(article_no="17")]}, "정수"),
        ({"answers": [_answer(article_no=0)]}, "정수"),
        ({"answers": [_answer(branch_no=True)]}, "정수"),
        ({"answers": [{"law_id": "011357", "article_no": 17}]}, "빠진 칸"),
        ({"anwsers": []}, "모르는 칸"),  # 오타
    ],
)
def test_common_mistakes_are_caught(changes, message):
    """직접 쓰다가 하기 쉬운 실수마다, 무엇을 고칠지 알 수 있는 메시지가 나온다."""
    with pytest.raises(EvalSetError, match=message):
        parse_question(_question(**changes))


# ── 파일 전체 ──────────────────────────────────────────────


def test_load_keeps_order_and_skips_blank_lines(tmp_path):
    """빈 줄은 건너뛰고, 파일에 적힌 순서대로 읽는다."""
    path = _write(
        tmp_path / "a.jsonl", _question(), "", _question(id="law-002", question="다른 질문")
    )
    assert [q.id for q in load_questions(path)] == ["law-001", "law-002"]


def test_load_reports_every_error_with_line_number(tmp_path):
    """오류가 여러 개면 첫 번째에서 멈추지 않고 줄 번호와 함께 모두 알려 준다."""
    path = _write(tmp_path / "a.jsonl", "{깨진 줄", _question(), _question(id="law-002", type="x"))
    with pytest.raises(EvalSetError) as caught:
        load_questions(path)
    assert "1행: JSON" in str(caught.value)
    assert "3행: type" in str(caught.value)
    assert "2행" not in str(caught.value)


def test_load_finds_duplicate_id_and_question(tmp_path):
    """같은 ID, 그리고 띄어쓰기와 물음표만 다른 같은 질문을 찾는다."""
    path = _write(
        tmp_path / "a.jsonl",
        _question(question="기록을 넘겨도 되나요?"),
        _question(question="다른 질문"),
        _question(id="law-003", question="기록을  넘겨도 되나요"),
    )
    with pytest.raises(EvalSetError) as caught:
        load_questions(path)
    assert "2행: id가 1행" in str(caught.value)
    assert "3행: 질문이 1행" in str(caught.value)


def test_load_empty_file_is_an_error(tmp_path):
    """문항이 0개면 점수를 낼 수 없으므로 통과시키지 않는다."""
    with pytest.raises(EvalSetError, match="문항이 없습니다"):
        load_questions(_write(tmp_path / "a.jsonl", ""))


# ── 정답 조문이 실제로 있는지 ─────────────────────────────────


def test_missing_answers_lists_only_absent_articles():
    """제28조는 있지만 제28조의9는 없는 것처럼, 가지번호까지 맞아야 있는 것이다."""
    q = parse_question(_question(type="multi", answers=[_answer(28), _answer(28, 9)]))
    assert missing_answers([q], {ArticleKey("011357", 28, 0)}) == [
        ("law-001", ArticleKey("011357", 28, 9))
    ]


# ── 실제 평가셋 파일 ────────────────────────────────────────


def test_committed_dataset_is_valid():
    """레포의 평가셋이 형식에 맞고, 이슈 #6의 기준(20문항 이상, 세 종류 모두 포함)을 지킨다.

    정답 조문이 실제로 있는지는 청크 파일이 필요해서 scripts/check_evalset.py로 확인한다.
    """
    # 이 파일의 두 단계 위(tests/unit → 레포 맨 위)에서 찾는다. 어느 폴더에서 실행해도 같다.
    root = Path(__file__).resolve().parents[2]
    for name in ("law_qa.jsonl", "law_qa_final.jsonl"):
        questions = load_questions(root / "eval/dataset" / name)
        assert len(questions) >= 20
        assert {q.type for q in questions} == {"single", "multi", "out_of_scope"}


def test_tuning_and_final_questions_do_not_overlap():
    """조정용 문항이 최종용에 섞이면 최종 점수가 부풀므로, 거의 같은 질문도 없어야 한다."""
    folder = Path(__file__).resolve().parents[2] / "eval/dataset"
    tuning = load_questions(folder / "law_qa.jsonl")
    final = load_questions(folder / "law_qa_final.jsonl")
    assert not {q.id for q in tuning} & {q.id for q in final}
    for a in tuning:
        for b in final:
            assert similarity(a.question, b.question) < SAME_GROUP, (a.id, b.id)
