"""받아 둔 결정문의 이름을 가리고, 써도 되는 것만 조각으로 나눠 저장하는 실행 스크립트.

실행 방법 (서버를 부르지 않는다):
    uv run scripts/build_decision_chunks.py
    uv run scripts/build_decision_chunks.py --stats eval/reports/decisions.json   # 건수만 저장

- 이름이 남았을지 모르는 결정문은 저장하지 않는다 (decision_mask.py의 판정).
- 가린 뒤 글이 똑같은 결정문은 하나만 남긴다. 같은 글이 검색 결과를 채우지 않게 하려는 것이다.
- 화면과 통계에는 건수만 나온다. 결과 파일은 git이 무시하는 data/processed에 둔다.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

from compliance_assistant.ingest.decision_collect import parse_date
from compliance_assistant.ingest.decision_mask import mask_decision
from compliance_assistant.rag.decision_chunking import build_decision_chunks

INPUT = Path("data/raw/decisions")
OUTPUT = Path("data/processed/decision_chunks.jsonl")


def main() -> None:
    ap = argparse.ArgumentParser(description="결정문 가리기와 자르기 (이슈 #25)")
    ap.add_argument("--stats", type=Path, help="연도별 건수를 저장할 JSON 경로")
    args = ap.parse_args()

    years: dict[str, Counter] = defaultdict(Counter)
    reasons: Counter = Counter()
    seen: set[str] = set()
    chunks = []
    for path in sorted(INPUT.glob("ppc_*.json")):
        number = path.stem.removeprefix("ppc_")
        data = json.loads(path.read_text(encoding="utf-8"))
        record = data.get("PpcService", {}).get("의결서")
        if not isinstance(record, dict):
            years["없음"]["본문 없음"] += 1
            continue
        day = parse_date(record.get("의결연월일")) or parse_date(record.get("의결일자"))
        count = years[str(day.year) if day else "없음"]
        masked = mask_decision(record)
        body = masked.sections.get("이유", "") + masked.sections.get("주문", "")
        if not masked.usable:
            count["제외"] += 1
            # "모르는 영문 낱말 8종" → 숫자를 떼고 종류별로 센다
            reasons.update({d.rsplit(" ", 1)[0] if d.endswith("종") else d for d in masked.doubts})
        elif not body.strip():
            count["본문 없음"] += 1
        elif body in seen:
            count["중복"] += 1
        else:
            seen.add(body)
            count["사용"] += 1
            chunks += build_decision_chunks(number, masked, day)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(asdict(c), ensure_ascii=False) for c in chunks]
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    total = sum(years.values(), Counter())
    for year in sorted(years):
        print(year, dict(years[year]))
    print("합계", dict(total), "/ 조각", len(chunks), "/ 제외 이유(겹침 있음)", dict(reasons))
    if args.stats:
        stats = {
            "years": {y: dict(years[y]) for y in sorted(years)},
            "total": dict(total),
            "chunks": len(chunks),
            "doubts": dict(reasons),
        }
        args.stats.write_text(
            json.dumps(stats, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
