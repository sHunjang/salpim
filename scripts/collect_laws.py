"""법령 3개를 수집하는 실행 스크립트.

한 줄 요약:
    법령ID로 고정한 법령 3개의 본문과 버전 목록을 받아 data/raw/laws/ 에 저장하고,
    받은 내용을 정리한 영수증(manifest.json)을 함께 남긴다.

실제 일은 src/compliance_assistant/ingest/ 의 law_api.py(요청하는 도구)와
law_collect.py(수집하고 영수증 만드는 로직)가 한다. 이 파일은 그것들을 "실행"하는 얇은 껍데기다.

실행 방법 (OC는 .env에서 uv가 환경변수로 넘겨준다. 이 스크립트는 .env를 직접 열지 않는다):
    uv run --env-file .env scripts/collect_laws.py --dry-run   # 서버를 부르지 않고 계획만 확인
    uv run --env-file .env scripts/collect_laws.py             # 수집 (캐시가 있으면 재사용)
    uv run --env-file .env scripts/collect_laws.py --refresh   # 캐시를 무시하고 모두 다시 받기

저장 위치: data/raw/laws/ (git이 무시하는 폴더라 저장된 원문은 레포에 올라가지 않는다)

안전 규칙:
    - 화면에는 건수·번호·날짜 같은 요약만 보여 준다. 조문 원문은 찍지 않는다.
    - OC는 화면, 파일, 오류 메시지 어디에도 나오지 않는다.
    - 요청 사이에 1.1초 이상 쉰다. 서버를 부르기 전에 몇 번 부를지 먼저 알려 준다.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from compliance_assistant.ingest.law_api import LawApiClient, LawApiError, oc_from_env
from compliance_assistant.ingest.law_collect import (
    LAW_IDS,
    MANIFEST_NAME,
    collect,
    plan_calls,
    utc_now,
    write_manifest,
)

DEFAULT_DIR = Path("data/raw/laws")


def print_plan(cache_dir: Path, refresh: bool, with_versions: bool) -> int:
    """ "무엇을 부르고 무엇은 캐시를 쓸지" 보여 주고, 서버를 부를 횟수를 돌려준다."""
    plan = plan_calls(cache_dir, LAW_IDS, refresh=refresh, with_versions=with_versions)
    print("== 수집 계획")
    for name, will_call in plan:
        print(f"  {'서버 호출' if will_call else '캐시 사용'}  {name}")
    n = sum(1 for _, will_call in plan if will_call)
    print(f"  → 서버 호출 {n}회 (요청 사이 1.1초 대기)")
    return n


def print_summary(manifest: dict) -> None:
    """수집 결과를 요약해서 보여 준다. 조문 내용은 보여 주지 않는다."""
    print(f"\n== 수집 결과 (실제 서버 호출 {manifest['calls_this_run']}회)")
    for law in manifest["laws"]:
        b, v = law["body"], law["versions"]
        print(f"\n[{law['law_id']}] {b['law_name']}")
        print(f"  공포번호 {b['promulgation_no']} / 공포 {b['promulgation_date']}", end="")
        print(f" / 시행 {b['effective_date']}")
        print(f"  조문단위 {b['article_units']} {b['article_unit_kinds']}")
        if b["article_effective_dates"]:
            print(f"  조문별 다른 시행일: {b['article_effective_dates']}")
        if not v["collected"]:
            print("  버전 목록: 받지 않음 (--with-versions로 시도, 사유는 manifest.json)")
            for w in law["warnings"]:
                print(f"  ⚠ 경고: {w}")
            continue
        print(f"  버전 목록: 전체 {v['total_count']}건 중 {v['returned_count']}건 받음")
        for item in v["versions"][:5]:  # 최대 100건이라 앞 5건만 보여 준다
            print(f"    - 공포번호 {item['공포번호']} / 시행 {item['시행일자']}", end="")
            print(f" / {item['현행연혁코드']}")
        if len(v["versions"]) > 5:
            print(f"    ... 외 {len(v['versions']) - 5}건 (manifest.json에 있음)")
        for w in law["warnings"]:
            print(f"  ⚠ 경고: {w}")


def main() -> None:
    ap = argparse.ArgumentParser(description="법령 3개 수집 (이슈 #4)")
    ap.add_argument("--dry-run", action="store_true", help="서버를 부르지 않고 계획만 보여 준다")
    ap.add_argument("--refresh", action="store_true", help="캐시를 무시하고 모두 다시 받는다")
    ap.add_argument(
        "--with-versions",
        action="store_true",
        help="버전 목록(eflaw 목록)도 받는다. 기본은 끔: 2026-12-23에 시간 초과 후 404였다",
    )
    ap.add_argument("--cache-dir", type=Path, default=DEFAULT_DIR, help="저장 폴더")
    # 서버가 느린 날이 있어 기다리는 시간을 바꿀 수 있게 했다 (2026-12-23에 30초로는 부족했다).
    ap.add_argument(
        "--timeout", type=float, default=30.0, help="요청 1회당 기다리는 최대 시간(초). 기본 30"
    )
    args = ap.parse_args()
    if args.timeout <= 0:  # 0이나 음수는 "기다리지 않음"이 되어 요청이 정상 동작하지 않는다
        ap.error("--timeout은 0보다 커야 합니다")

    print_plan(args.cache_dir, args.refresh, args.with_versions)
    if args.dry_run:
        print("\n(--dry-run: 서버를 부르지 않고 끝냅니다)")
        return

    try:
        oc = oc_from_env()  # 환경변수에서 읽는다. 없으면 값 없이 안내만 하고 LawApiError
        client = LawApiClient(oc, args.cache_dir, timeout=args.timeout)
        manifest = collect(
            client, LAW_IDS, utc_now(), refresh=args.refresh, with_versions=args.with_versions
        )
        write_manifest(manifest, args.cache_dir / MANIFEST_NAME, oc)
    except LawApiError as e:
        # 메시지에는 URL과 OC가 들어 있지 않다 (law_api.py가 보장). 그대로 보여 줘도 안전하다.
        raise SystemExit(f"수집 실패: {e}") from None

    print_summary(manifest)
    print(f"\nmanifest: {args.cache_dir / MANIFEST_NAME}")


if __name__ == "__main__":
    main()
