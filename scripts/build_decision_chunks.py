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
from compliance_assistant.ingest.decision_mask import applicant_names, mask_decision
from compliance_assistant.rag.decision_chunking import build_decision_chunks

INPUT = Path("data/raw/decisions")
# 사람이 찾은 서비스·기관 이름 (한 줄에 하나). 회사 이름이라 레포가 아니라 이 컴퓨터에만 둔다
LOCAL_NAMES = Path("data/raw/decisions/extra_names.txt")
MIN_SHARED = 4  # 다른 결정문에도 적용할 신청인 이름의 최소 글자 수. 짧으면 일반 낱말까지 가린다
OUTPUT = Path("data/processed/decision_chunks.jsonl")


def load_records() -> dict[str, dict | None]:
    """저장본을 모두 읽는다. 본문이 없는 응답은 None으로 둔다."""
    records: dict[str, dict | None] = {}
    for path in sorted(INPUT.glob("ppc_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        record = data.get("PpcService", {}).get("의결서")
        records[path.stem.removeprefix("ppc_")] = record if isinstance(record, dict) else None
    return records


def shared_names(records: dict[str, dict | None]) -> list[str]:
    """모든 결정문에서 가릴 이름: 신청인 이름 전체 + 사람이 찾은 이름."""
    names = {
        name
        for record in records.values()
        if record
        for name in applicant_names(record.get("신청인"))
        if len(name.replace(" ", "")) >= MIN_SHARED
    }
    if LOCAL_NAMES.exists():
        lines = LOCAL_NAMES.read_text(encoding="utf-8").splitlines()
        names |= {line.strip() for line in lines if line.strip()}
    return sorted(names)


def main() -> None:
    ap = argparse.ArgumentParser(description="결정문 가리기와 자르기 (이슈 #25)")
    ap.add_argument("--stats", type=Path, help="연도별 건수를 저장할 JSON 경로")
    ap.add_argument(
        "--without-local-names", action="store_true", help="이름 목록 없이 만든다 (시험용)"
    )
    args = ap.parse_args()

    years: dict[str, Counter] = defaultdict(Counter)
    reasons: Counter = Counter()
    seen: set[str] = set()
    chunks = []
    if not LOCAL_NAMES.exists() and not args.without_local_names:
        raise SystemExit(
            f"{LOCAL_NAMES} 가 없습니다. 이 목록이 없으면 서비스 이름이 남습니다.\n"
            "시험용으로만 만들려면 --without-local-names를 붙이세요."
        )
    records = load_records()
    extra = shared_names(records)
    print(f"결정문 {len(records)}건, 함께 가릴 이름 {len(extra)}개")
    for number, record in records.items():
        if record is None:
            years["없음"]["본문 없음"] += 1
            continue
        day = parse_date(record.get("의결연월일")) or parse_date(record.get("의결일자"))
        count = years[str(day.year) if day else "없음"]
        masked = mask_decision(record, extra)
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
