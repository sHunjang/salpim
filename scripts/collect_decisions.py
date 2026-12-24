"""개인정보보호위원회 결정문 표본을 받는 실행 스크립트 (이슈 #25).

실행 방법 (OC는 uv가 .env에서 환경변수로 넘겨준다. 이 스크립트는 .env를 직접 열지 않는다):
    uv run --env-file .env scripts/collect_decisions.py --dry-run    # 호출하지 않고 계획만
    uv run --env-file .env scripts/collect_decisions.py --limit 20   # 목록 1회 + 본문 20회

안전 규칙:
    - 화면에는 번호·날짜·글자 수만 보여 준다. 본문과 신청인은 기업명이 있을 수 있어 찍지 않는다.
    - 한 번에 받는 양을 MAX_LIMIT로 막아 둔다. 전체 수집은 사용자 확인을 받은 뒤에 연다.
    - 요청 사이 1.1초 이상 쉬고, 받은 것은 data/raw/decisions에 저장해 다시 부르지 않는다.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from compliance_assistant.ingest.decision_collect import (
    decision_id,
    fetch_body,
    fetch_list,
    pick_sample,
)
from compliance_assistant.ingest.law_api import LawApiClient, LawApiError, oc_from_env

DEFAULT_DIR = Path("data/raw/decisions")
MAX_LIMIT = 20


def main() -> None:
    ap = argparse.ArgumentParser(description="결정문 표본 수집 (이슈 #25)")
    ap.add_argument("--limit", type=int, default=20, help=f"본문을 받을 건수 (최대 {MAX_LIMIT})")
    ap.add_argument("--dry-run", action="store_true", help="서버를 부르지 않고 계획만 보여 준다")
    ap.add_argument("--timeout", type=float, default=30.0, help="요청 1회당 최대 대기 시간(초)")
    args = ap.parse_args()
    if not 1 <= args.limit <= MAX_LIMIT:
        ap.error(f"--limit은 1~{MAX_LIMIT} 사이여야 합니다")
    if args.timeout <= 0:
        ap.error("--timeout은 0보다 커야 합니다")

    print(f"계획: 목록 1회 + 본문 최대 {args.limit}회 (저장본이 있으면 호출하지 않음)")
    if args.dry_run:
        return

    try:
        client = LawApiClient(oc_from_env(), DEFAULT_DIR, timeout=args.timeout)
        sample = pick_sample(fetch_list(client), args.limit)
    except LawApiError as e:
        raise SystemExit(f"목록 수집 실패: {e}") from None

    failed = 0
    for item in sample:
        number = decision_id(item)
        try:
            body = fetch_body(client, number)
        except LawApiError as e:  # 한 건이 실패해도 나머지는 계속 받는다
            failed += 1
            print(f"  {number}  실패: {e}", flush=True)
            continue
        print(f"  {number}  의결일 {item.get('의결일') or '없음'}  {len(str(body))}자", flush=True)
    print(f"받음 {len(sample) - failed}건, 실패 {failed}건, 실제 호출 {client.calls}회")


if __name__ == "__main__":
    main()
