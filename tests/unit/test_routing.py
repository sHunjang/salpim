"""도구 라우팅: 규칙, 애매할 때의 처리, 기능별 결과. 모델은 가짜다."""

import json
from pathlib import Path

import numpy as np
import pytest

from compliance_assistant.rag.decision_search import load_vectors, save_vectors, vector_key
from compliance_assistant.rag.qa import QaResult
from compliance_assistant.rag.retrieval import EMBEDDING_MODELS
from compliance_assistant.routing import assistant as module
from compliance_assistant.routing.assistant import Assistant
from compliance_assistant.routing.router import (
    DECISION,
    IMPACT,
    LAW,
    NOTICE,
    POLICY,
    Choice,
    Router,
    by_rule,
)


@pytest.mark.parametrize(
    ("question", "tool"),
    [
        ("탈퇴 회원 정보를 안 지워 처분받은 사례 있나요", DECISION),
        ("우리 처리방침 점검해 줘", POLICY),
        ("제재 사례처럼 되지 않게 우리 처리방침을 점검해 줘", POLICY),
        ("챗봇 AI 안내 문구 검토해 줘", NOTICE),
        ("우리 AI가 고영향인지 진단해 줘", IMPACT),
        ("처리방침 말고 AI 고지 문구만 봐 줘", NOTICE),
        # 같은 낱말이 있어도 법을 묻는 질문은 규칙이 정하지 않는다
        ("처리방침에 꼭 적어야 하는 항목은?", None),
        ("고영향 AI를 내놓기 전에 꼭 평가해야 하나요?", None),
        ("AI가 만든 사진이라고 표시해야 하나요?", None),
        # 두 기능에 걸리면 정하지 않는다
        ("처리방침이랑 고영향 AI 둘 다 점검해 줘", None),
    ],
)
def test_rules(question, tool):
    assert by_rule(question) == tool


class Encoder:
    """ "법", "방침", "김치"가 들어 있는지만 본다."""

    def encode_queries(self, texts):
        return [[float(w in t) + 0.01 for w in ("법", "방침", "김치")] for t in texts]

    encode_documents = encode_queries


ROUTER = Router(Encoder(), [("법", LAW), ("방침", POLICY), ("김치", "refuse")])


def test_embedding_moves_to_a_check_only_when_asked_to_review():
    assert ROUTER.choose("방침 좀 확인하고 싶어요") == Choice(POLICY)
    # 부탁하는 말이 없으면 법령에서 답하고 제안만 한다
    assert ROUTER.choose("방침은 어디에 두나요") == Choice(LAW, suggest=POLICY)


@pytest.mark.parametrize(
    "question",
    [
        "개인정보 유출 사건이 나면 며칠 안에 신고해야 하나요?",
        "고영향 AI 사업자는 위험을 점검해야 하나요?",
        "해킹 사건이 발생하면 누구에게 알리나요?",
    ],
)
def test_duty_questions_stay_with_the_law(question):
    assert ROUTER.choose(question).tool == LAW


def test_refusal_is_left_to_the_law_search():
    assert ROUTER.choose("김치 레시피") == Choice(LAW)


class Qa:
    encoder = Encoder()

    def ask(self, question):
        return QaResult(question, "answered", "답")


def test_assistant_uses_the_tool_the_user_picked():
    assistant = Assistant(Qa(), ROUTER)
    assert assistant.ask("우리 방침 점검해 줘").result is None
    reply = assistant.ask("우리 방침 점검해 줘", LAW)
    assert (reply.tool, reply.result.answer) == (LAW, "답")


def test_decisions_are_masked_and_numbers_hidden(monkeypatch):
    from compliance_assistant.rag.decision_search import DecisionHit

    asked = []

    def fake(_collection, _encoder, question, top_k):
        asked.append(question)
        return [DecisionHit("987654", "ppc:987654:1", "사실", "2025-01-02", 0.9, "○○는")]

    monkeypatch.setattr(module, "search_decisions", fake)
    reply = Assistant(Qa(), ROUTER, decisions=object()).ask("010-1234-5678 유출 사례")
    assert asked == ["[전화번호] 유출 사례"]
    assert reply.result.decisions[0].text == "○○는"
    assert "987654" not in str(reply)  # 번호로 처분받은 곳을 찾아낼 수 있다


def test_no_decisions_on_this_server():
    result = Assistant(Qa(), ROUTER).ask("유출 사례").result
    assert (result.available, result.decisions) == (False, [])


def test_stale_vectors_are_refused(tmp_path):
    spec = EMBEDDING_MODELS["bge-m3"]
    rows = [{"chunk_id": "a", "text": "글"}]
    path = tmp_path / "v.npz"
    save_vectors(path, vector_key(rows, spec), np.ones((1, 2)))
    assert load_vectors(path, vector_key(rows, spec)) == [[1.0, 1.0]]
    with pytest.raises(ValueError, match="build_decision_vectors"):
        load_vectors(path, vector_key([{"chunk_id": "a", "text": "바뀐 글"}], spec))


@pytest.mark.parametrize("content", [b"", b"PK broken", b"plain"])
def test_broken_vectors_only_turn_off_decisions(tmp_path, monkeypatch, content):
    chunks, vectors = tmp_path / "c.jsonl", tmp_path / "v.npz"
    chunks.write_text('{"chunk_id": "a", "text": "글"}\n', encoding="utf-8")
    vectors.write_bytes(content)
    monkeypatch.setattr(module, "DECISION_CHUNKS", chunks)
    monkeypatch.setattr(module, "DECISION_VECTORS", vectors)
    monkeypatch.setattr(module, "load_service", Qa)
    assistant = module.load_assistant()
    assert assistant.decisions is None
    assert assistant.ask("질문", LAW).result.answer == "답"


def test_unseen_sentences_do_not_repeat_the_examples():
    """시험 문장이 라우터의 예시와 비슷하면 점수가 부풀려진다."""
    from compliance_assistant.training.dataset import SAME_GROUP, parse_source, similarity

    examples = parse_source(module.EXAMPLES.read_text(encoding="utf-8"), "tool")
    lines = Path("eval/dataset/routing.jsonl").read_text(encoding="utf-8").splitlines()
    texts = [json.loads(line)["text"] for line in lines]
    close = [t for t in texts if any(similarity(t, e.text) >= SAME_GROUP for e in examples)]
    assert close == []
