"""metrics.py와 retrieval.py 테스트. 실제 모델 대신 단어 수를 세는 가짜 벡터를 쓴다."""

from __future__ import annotations

import pytest

from compliance_assistant.rag.evalset import ArticleKey
from compliance_assistant.rag.metrics import recall_at_k, reciprocal_rank, unique_in_order
from compliance_assistant.rag.retrieval import build_index, open_client, search


def test_recall_counts_share_of_answers():
    """정답 2개 중 상위 2개 안에 1개만 있으면 0.5, 3개까지 보면 1.0이다."""
    assert recall_at_k(["a", "x", "b"], ["a", "b"], 2) == 0.5
    assert recall_at_k(["a", "x", "b"], ["a", "b"], 3) == 1.0
    assert recall_at_k(["x"], ["a"], 5) == 0.0


@pytest.mark.parametrize(("answers", "k"), [([], 5), (["a"], 0)])
def test_recall_rejects_meaningless_input(answers, k):
    """정답이 없거나 k가 0이면 0점이 아니라 오류다. 조용히 평균에 섞이면 안 된다."""
    with pytest.raises(ValueError):
        recall_at_k(["a"], answers, k)


def test_reciprocal_rank_uses_first_answer():
    """첫 정답이 2등이면 1/2, 없으면 0."""
    assert reciprocal_rank(["x", "b", "a"], ["a", "b"]) == 0.5
    assert reciprocal_rank(["x"], ["a"]) == 0.0


def test_unique_in_order():
    """겹치는 것은 처음 나온 자리만 남긴다."""
    assert unique_in_order(["b", "a", "b"]) == ["b", "a"]


class WordCountEncoder:
    """정해 둔 단어가 몇 번 나오는지를 벡터로 쓰는 가짜 모델. 결과를 손으로 계산할 수 있다."""

    WORDS = ("파기", "동의", "표시")

    def _encode(self, texts):
        return [[t.count(w) + 0.01 for w in self.WORDS] for t in texts]

    encode_queries = encode_documents = _encode


def _row(chunk_id: str, article_no: int, text: str) -> dict:
    return {
        "chunk_id": chunk_id,
        "law_id": "999999",
        "law_name": "가짜법",
        "article_no": article_no,
        "branch_no": 0,
        "effective_date": "2026-01-22",
        "text": text,
    }


def test_search_merges_pieces_of_one_article():
    """나뉜 조각 두 개가 모두 가까워도 조문은 한 번만 나오고, 더 가까운 조각이 남는다."""
    rows = [
        _row("a#1", 1, "파기 동의"),
        _row("a#2", 1, "파기"),
        _row("b", 2, "동의"),
        _row("c", 3, "표시"),
    ]
    encoder = WordCountEncoder()
    collection = build_index(open_client(), "merge-test", rows, encoder)
    hits = search(collection, encoder, "파기", top_k=2)
    assert [h.article for h in hits] == [ArticleKey("999999", 1, 0), ArticleKey("999999", 2, 0)]
    assert hits[0].chunk_id == "a#2"
    assert hits[0].similarity > hits[1].similarity


def test_build_index_refuses_to_reuse_name():
    """같은 이름의 묶음이 있으면 멈춘다. 다른 모델의 벡터가 섞이는 것을 막는다."""
    client, encoder = open_client(), WordCountEncoder()
    build_index(client, "same-name", [_row("a", 1, "파기")], encoder)
    with pytest.raises(Exception, match="exists"):
        build_index(client, "same-name", [_row("a", 1, "파기")], encoder)
