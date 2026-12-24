"""결정례 검색 테스트. 진짜 모델 대신 낱말이 있는지만 보는 가짜 인코더를 쓴다."""

import json
import uuid
from pathlib import Path

from compliance_assistant.rag import decision_search as ds
from compliance_assistant.rag.retrieval import open_client


class FakeEncoder:
    def _encode(self, texts):
        return [[float("사과" in t) + 0.01, float("바다" in t) + 0.01] for t in texts]

    encode_queries = encode_documents = _encode


def row(n: str, piece: int, text: str, day: str | None = None) -> dict:
    return {
        "chunk_id": f"ppc:{n}:{piece}",
        "decision_id": n,
        "kind": "사실",
        "decided_on": day,
        "text": text,
    }


def test_search_merges_pieces_and_keeps_undated(monkeypatch):
    monkeypatch.setattr(ds, "COLLECTION", f"t-{uuid.uuid4().hex}")
    rows = [row("1", 1, "사과"), row("1", 2, "사과 사건"), row("2", 1, "바다", "2026-01-02")]
    index = ds.build_decision_index(open_client(), rows, FakeEncoder())
    hits = ds.search_decisions(index, FakeEncoder(), "사과", 5)
    assert [h.decision_id for h in hits] == ["1", "2"]
    assert [h.decided_on for h in hits] == [None, "2026-01-02"]


def test_rerank_changes_order_only():
    hits = [ds.DecisionHit(str(n), "c", "사실", None, 0.5, "가" * n) for n in (1, 2, 3)]

    class ByLength:
        def score(self, _question, texts):
            return [float(len(t)) for t in texts]

    assert [h.decision_id for h in ds.rerank_decisions("q", hits, ByLength())] == ["3", "2", "1"]
    assert ds.rerank_decisions("q", [], ByLength()) == []


def test_eval_questions_are_well_formed():
    lines = Path("eval/dataset/decision_qa.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    assert len({r["id"] for r in rows}) == len({r["question"] for r in rows}) == len(rows)
    assert all(set(r) == {"id", "question", "answers"} and r["answers"] for r in rows)
