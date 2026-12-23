"""평가셋을 검사하고, 정답 조문의 제목을 보여 주는 실행 스크립트.

한 줄 요약:
    eval/dataset/law_qa.jsonl 의 형식과 정답 조문을 확인하고, 문항 구성을 표로 보여 준다.

실행 방법 (청크 파일이 먼저 있어야 한다: uv run scripts/build_chunks.py):
    uv run scripts/check_evalset.py

왜 조문 제목을 보여 주는가:
    번호가 실제로 있어도 엉뚱한 조문일 수 있다. 질문 옆에 제목이 있으면 사람이 바로 알아챈다.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from compliance_assistant.rag.evalset import (
    ArticleKey,
    EvalSetError,
    load_questions,
    missing_answers,
)

DEFAULT_DATASET = Path("eval/dataset/law_qa.jsonl")
DEFAULT_CHUNKS = Path("data/processed/chunks.jsonl")


def load_articles(path: Path) -> dict[ArticleKey, str]:
    """청크 파일에서 {조문 열쇠: "법령명 제N조의M(제목)"}을 만든다. 나뉜 조각은 하나로 합쳐진다."""
    articles: dict[ArticleKey, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        branch = f"의{c['branch_no']}" if c["branch_no"] else ""
        key = ArticleKey(c["law_id"], c["article_no"], c["branch_no"])
        articles[key] = f"{c['law_name']} 제{c['article_no']}조{branch}({c['title']})"
    return articles


def main() -> None:
    ap = argparse.ArgumentParser(description="평가셋 검사 (이슈 #6)")
    ap.add_argument("--dataset", type=Path, default=DEFAULT_DATASET, help="평가셋 파일")
    ap.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS, help="청크 파일")
    args = ap.parse_args()
    for path in (args.dataset, args.chunks):
        if not path.exists():
            raise SystemExit(f"파일이 없습니다: {path}")

    try:
        questions = load_questions(args.dataset)
    except EvalSetError as e:
        raise SystemExit(str(e)) from None

    articles = load_articles(args.chunks)
    for q in questions:
        print(f"[{q.id}] ({q.type}) {q.question}")
        for key in q.answers:
            print(f"    → {articles.get(key, f'⚠ 없는 조문: {key}')}")

    print(f"\n문항 {len(questions)}개: {dict(Counter(q.type for q in questions))}")
    if missing := missing_answers(questions, set(articles)):
        raise SystemExit(f"실제로 없는 정답 조문이 {len(missing)}개 있습니다. 위의 ⚠를 고치세요.")
    print("형식과 정답 조문의 존재를 확인했습니다. 정답이 맞는지는 제목을 보고 직접 확인하세요.")


if __name__ == "__main__":
    main()
