"""개인정보보호위원회 결정문을 받는 실행 스크립트 (이슈 #25).

실행 방법 (OC는 uv가 .env에서 환경변수로 넘겨준다. 이 스크립트는 .env를 직접 열지 않는다):
    uv run --env-file .env scripts/collect_decisions.py --dry-run    # 호출하지 않고 계획만
    uv run --env-file .env scripts/collect_decisions.py --limit 20   # 목록 1회 + 본문 20회
    uv run --env-file .env scripts/collect_decisions.py --all        # 전부 (약 920건, 20~25분)

안전 규칙:
    - 화면에는 번호·날짜·글자 수만 보여 준다. 본문과 신청인은 기업명이 있을 수 있어 찍지 않는다.
    - 보통은 MAX_LIMIT건까지만 받는다. --all은 사용자 확인을 받고 쓴다 (2026-12-24 확인받음).
    - 연속으로 MAX_FAILS번 실패하면 멈춘다. 다시 실행하면 받은 것은 건너뛰고 이어서 받는다.
    - 요청 사이 1.1초 이상 쉬고, 받은 것은 data/raw/decisions에 저장해 다시 부르지 않는다.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from compliance_assistant.ingest.decision_collect import (
    decision_id,
    fetch_all_lists,
    fetch_body,
    fetch_list,
    pick_sample,
)
from compliance_assistant.ingest.law_api import LawApiClient, LawApiError, oc_from_env

DEFAULT_DIR = Path("data/raw/decisions")
MAX_LIMIT = 20
MAX_FAILS = 5


def main() -> None:
    ap = argparse.ArgumentParser(description="결정문 표본 수집 (이슈 #25)")
    ap.add_argument("--limit", type=int, default=20, help=f"본문을 받을 건수 (최대 {MAX_LIMIT})")
    ap.add_argument("--all", action="store_true", help="전부 받는다 (약 920건)")
    ap.add_argument(
        "--refresh-list", action="store_true", help="--all에서 목록을 다시 받아 새 결정문을 찾는다"
    )
    ap.add_argument("--dry-run", action="store_true", help="서버를 부르지 않고 계획만 보여 준다")
    ap.add_argument("--timeout", type=float, default=30.0, help="요청 1회당 최대 대기 시간(초)")
    args = ap.parse_args()
    if not 1 <= args.limit <= MAX_LIMIT:
        ap.error(f"--limit은 1~{MAX_LIMIT} 사이여야 합니다")
    if args.timeout <= 0:
        ap.error("--timeout은 0보다 커야 합니다")

    plan = "목록 전체 + 본문 전부" if args.all else f"목록 1회 + 본문 최대 {args.limit}회"
    print(f"계획: {plan} (저장본이 있으면 호출하지 않음)", flush=True)
    if args.dry_run:
        return

    try:
        client = LawApiClient(oc_from_env(), DEFAULT_DIR, timeout=args.timeout)
        if args.all:
            sample = fetch_all_lists(client, refresh=args.refresh_list)
        else:
            sample = pick_sample(fetch_list(client), args.limit)
    except LawApiError as e:
        raise SystemExit(f"목록 수집 실패: {e}") from None

    print(f"대상 {len(sample)}건", flush=True)
    failed = in_a_row = done = 0
    for item in sample:
        number = decision_id(item)
        try:
            body = fetch_body(client, number)
        except LawApiError as e:  # 한 건이 실패해도 나머지는 계속 받는다
            failed += 1
            in_a_row += 1
            print(f"  {number}  실패: {e}", flush=True)
            if in_a_row >= MAX_FAILS:
                print(f"연속 {MAX_FAILS}번 실패해서 멈춥니다. 나중에 다시 실행하세요.")
                break
            continue
        in_a_row = 0
        done += 1
        if args.all:
            if done % 100 == 0:
                print(f"  {done}건 받음", flush=True)
            continue
        print(f"  {number}  의결일 {item.get('의결일') or '없음'}  {len(str(body))}자", flush=True)
    print(f"받음 {done}건, 실패 {failed}건, 실제 호출 {client.calls}회")


if __name__ == "__main__":
    main()
