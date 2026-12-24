"""조문이 가리키는 다른 조문을 찾아 잇는다.

한 줄 요약:
    과태료 조문의 "제21조제1항을 위반하여" 같은 글에서 번호를 읽어, 의무와 과태료를 잇는다.

처리 순서:
    1) find_references : 조문 글에서 우리가 가진 법령의 조문 번호만 뽑는다
    2) build_links     : 모든 조문을 읽어 "누가 누구를 가리키나"를 양쪽 방향으로 적어 둔다
    3) add_linked      : 검색 상위 조문 뒤에, 1등 조문과 이어진 조문을 하나 더한다

어느 법의 조문인지 정하는 규칙:
    「형법」 제129조         → 다른 법률이므로 버린다. 단, 우리가 가진 법 이름이면 그 법의 조문이다
    같은 법 제6조            → 바로 앞에 나온 다른 법률을 뜻하므로 버린다
    (시행령에서) 법 제32조   → 그 시행령의 모법인 법률의 조문이다
    그냥 제32조              → 지금 읽는 법의 조문이다
    "제5조 및 제5조의2"처럼 이어서 적은 번호는 앞 번호와 같은 법으로 본다
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence

from compliance_assistant.rag.evalset import ArticleKey
from compliance_assistant.rag.retrieval import SearchHit

KEEP = 5  # 검색 순위대로 남길 조문 수
EXTRA = 1  # 연결을 따라 더할 조문 수. 늘려도 점수가 오르지 않았다 (docs/tech-decisions.md 010)

_ARTICLE = re.compile(r"제(\d+)조(?:의(\d+))?")
# 번호와 번호 사이에 이런 말만 있으면 "이어서 적은 번호"다 (제1항ㆍ제2항, 각 호, 부터, 까지, 및 …)
_JOIN = re.compile(r"(?:제\d+(?:항|호)(?:의\d+)?|[가-하]목|각 호|부터|까지|및|또는|[,ㆍ·\s])*")
_NAMED = re.compile(r"「([^」]+)」\s*(?:\([^()]*\)\s*)?$")  # 「법 이름」 또는 「법 이름」(이하 …)
_SAME_LAW = re.compile(r"같은 (?:법|영)(?: 시행령)?\s*$")
_PARENT_LAW = re.compile(r"(?:^|[^가-힣])법\s*$")  # "기본법"의 "법"이 아니라 홀로 쓴 "법"


def _keys_by_number(rows: Iterable[Mapping]) -> dict[str, list[ArticleKey]]:
    """법령ID → 조문 열쇠를 번호 순서로. "제15조부터 제18조까지"를 펼칠 때 쓴다."""
    keys = {ArticleKey(r["law_id"], r["article_no"], r["branch_no"]) for r in rows}
    result: dict[str, list[ArticleKey]] = {}
    for key in sorted(keys):
        result.setdefault(key.law_id, []).append(key)
    return result


def find_references(
    text: str, law_id: str, laws: Mapping[str, str], articles: Mapping[str, list[ArticleKey]]
) -> set[ArticleKey]:
    """조문 글 하나에서 가리키는 조문을 뽑는다. 없는 조문(삭제됨)은 넣지 않는다.

    laws는 {법령 이름: 법령ID}, articles는 {법령ID: 조문 목록}이다.
    """
    name = next(n for n, i in laws.items() if i == law_id)
    parent = laws.get(name.removesuffix(" 시행령")) if name.endswith(" 시행령") else None
    text = re.sub(r"^제\d+조(?:의\d+)?(?:\([^)]*\))?", "", text)  # 자기 제목은 뺀다

    found: set[ArticleKey] = set()
    previous: tuple[int, str | None, ArticleKey | None] | None = None  # (끝난 곳, 법, 조문)
    for m in _ARTICLE.finditer(text):
        before = text[: m.start()]
        gap = text[previous[0] : m.start()] if previous else ""
        law: str | None
        if named := _NAMED.search(before):
            law = laws.get(named[1])
        elif _SAME_LAW.search(before):
            law = None
        elif parent and _PARENT_LAW.search(before):
            law = parent
        elif previous and _JOIN.fullmatch(gap):
            law = previous[1]
        else:
            law = law_id

        key = ArticleKey(law, int(m[1]), int(m[2] or 0)) if law else None
        if key:
            start = previous[2] if previous and "부터" in gap and _JOIN.fullmatch(gap) else None
            if start and start.law_id == law and re.match(r"(?:제\d+[항호])*까지", text[m.end() :]):
                found.update(k for k in articles[law] if start <= k <= key)
            elif key in articles[law]:
                found.add(key)
        previous = (m.end(), law, key)
    return found


def build_links(rows: Iterable[Mapping]) -> dict[ArticleKey, set[ArticleKey]]:
    """조문마다 "가리키는 조문"과 "나를 가리키는 조문"을 합쳐 적는다.

    양쪽을 다 보는 이유: 과태료 조문은 의무 조문을 가리키지만 그 반대는 없다.
    의무 조문을 먼저 찾은 질문에서도 과태료 조문으로 갈 수 있어야 한다.
    """
    rows = list(rows)
    laws = {r["law_name"]: r["law_id"] for r in rows}
    articles = _keys_by_number(rows)
    links: dict[ArticleKey, set[ArticleKey]] = {k: set() for ks in articles.values() for k in ks}
    for r in rows:
        source = ArticleKey(r["law_id"], r["article_no"], r["branch_no"])
        for target in find_references(r["text"], r["law_id"], laws, articles) - {source}:
            links[source].add(target)
            links[target].add(source)
    return links


def add_linked(
    ranked: Sequence[SearchHit],
    by_similarity: Sequence[SearchHit],
    links: Mapping[ArticleKey, set[ArticleKey]],
    *,
    keep: int = KEEP,
    extra: int = EXTRA,
) -> list[SearchHit]:
    """상위 keep개 뒤에, 1등 조문과 이어진 조문 중 질문과 가장 가까운 것을 extra개 더한다.

    by_similarity는 벡터 검색이 매긴 전체 순위다. 과태료 조문 하나가 35개 조문과 이어져 있어
    모두 넣을 수 없으므로, 이 순위로 고른다. 원래 상위 조문은 빼지 않는다.
    """
    top = list(ranked[:keep])
    if not top:
        return []
    wanted = links.get(top[0].article, set()) - {h.article for h in top}
    return top + [h for h in by_similarity if h.article in wanted][:extra]
