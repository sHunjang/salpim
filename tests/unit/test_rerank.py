"""rerank.py 테스트. 실제 모델 대신 정해 둔 점수를 주는 가짜를 쓴다."""

from __future__ import annotations

from compliance_assistant.rag.evalset import ArticleKey
from compliance_assistant.rag.rerank import group_by_article, rerank
from compliance_assistant.rag.retrieval import SearchHit


class FakeScorer:
    """조문 글마다 정해 둔 점수를 준다."""

    def __init__(self, scores: dict[str, float]) -> None:
        self.scores = scores
        self.seen: list[str] = []

    def score(self, question, texts):
        self.seen += texts
        return [self.scores[t.split("\n")[1]] for t in texts]  # 첫 줄은 법령 이름


def _row(article: int, piece: int, text: str) -> dict:
    return {
        "law_id": "011357",
        "law_name": "가짜법",
        "article_no": article,
        "branch_no": 0,
        "chunk_id": f"011357:{article}:0#{piece}",
        "text": text,
    }


def _hit(article: int, similarity: float) -> SearchHit:
    return SearchHit(ArticleKey("011357", article, 0), f"011357:{article}:0#1", similarity)


ROWS = [_row(1, 1, "가"), _row(2, 1, "나"), _row(2, 2, "다"), _row(3, 1, "라")]
CHUNKS = group_by_article(ROWS)
HITS = [_hit(1, 0.9), _hit(2, 0.8)]


def test_article_is_ranked_by_its_best_piece():
    """제2조는 첫 조각이 낮아도 둘째 조각이 가장 높으므로 1등이 되고, 그 조각을 가리킨다."""
    ranked = rerank("질문", HITS, CHUNKS, FakeScorer({"가": 0.5, "나": 0.1, "다": 0.7}))
    assert [h.article.article_no for h in ranked] == [2, 1]
    assert ranked[0].chunk_id == "011357:2:0#2"
    assert ranked[0].similarity == 0.8  # 벡터 검색의 값은 바꾸지 않는다


def test_only_candidates_are_scored():
    """후보가 아닌 제3조는 읽지 않는다. 읽는 글에는 법령 이름이 붙는다."""
    scorer = FakeScorer({"가": 1, "나": 1, "다": 1})
    ranked = rerank("질문", HITS, CHUNKS, scorer)
    assert len(ranked) == 2
    assert scorer.seen == ["가짜법\n가", "가짜법\n나", "가짜법\n다"]


def test_same_score_keeps_search_order():
    """점수가 같으면 벡터 검색의 순위를 따른다. 돌릴 때마다 순서가 바뀌면 안 된다."""
    ranked = rerank("질문", HITS, CHUNKS, FakeScorer({"가": 1, "나": 1, "다": 1}))
    assert [h.article.article_no for h in ranked] == [1, 2]


def test_no_candidates():
    assert rerank("질문", [], CHUNKS, FakeScorer({})) == []
