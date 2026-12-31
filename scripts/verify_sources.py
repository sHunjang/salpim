"""데이터 출처 재검증 스크립트 (이슈 #3).

.claude/rules/data-ingest.md "이전 시도에서 확인한 사실"을 실제 호출로 다시 확인한다.
원문은 data/raw/verify/ (git 무시)에만 저장하고, 화면에는 요약(건수·필드 이름·날짜)만 찍는다.

실행 (OC는 .env에서 uv가 환경변수로 넘긴다. 이 스크립트는 .env 파일을 직접 열지 않는다):
    uv run --env-file .env scripts/verify_sources.py           # 캐시가 있으면 재사용
    uv run --env-file .env scripts/verify_sources.py --refresh # 캐시 무시하고 다시 호출

안전 규칙:
    - 인증서 검증을 끄지 않는다 (기본 SSL 컨텍스트 그대로).
    - 호출 사이 최소 1.1초 간격.
    - 응답은 sanitize(링크 필드 제거 + OC= 가림) 후에만 저장·출력하고,
      저장·출력 직전에 실제 OC 값이 남았는지 assert_no_secret으로 한 번 더 검사한다.
    - 예외 메시지에도 URL(=OC 포함)을 넣지 않는다.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

from compliance_assistant.ingest.redact import assert_no_secret, mask_oc_params, sanitize

BASE = "https://www.law.go.kr/DRF/"  # 공식 가이드의 호출 주소 (2026-12-21 확인)
CACHE_DIR = Path("data/raw/verify")
MIN_INTERVAL = 1.1  # 초. 규칙은 1초 이상, 여유를 둔다.

# .claude/rules/data-ingest.md에 고정한 법령ID. 이름 검색의 첫 결과를 쓰지 않는다.
LAW_IDS = {
    "011357": "개인정보 보호법",
    "014820": "인공지능 발전과 신뢰 기반 조성 등에 관한 기본법",
    "015032": "인공지능 발전과 신뢰 기반 조성 등에 관한 기본법 시행령",
}

_last_call = 0.0


def get_oc() -> str:
    """환경변수에서 OC를 읽는다. 없으면 값 없이 안내만 하고 끝낸다."""
    oc = os.environ.get("LAW_API_OC", "").strip()
    if not oc:
        sys.exit("LAW_API_OC 환경변수가 없습니다. `uv run --env-file .env ...`로 실행하세요.")
    return oc


def call(
    oc: str, endpoint: str, params: dict[str, str], name: str, refresh: bool | set[str]
) -> Any:
    """API를 호출하고 sanitize한 결과를 돌려준다. 캐시가 있으면 호출하지 않는다.

    반환값: JSON이면 dict, 아니면 {"_text": 태그를 뺀 본문 앞 300자} (예: 미신청 오류 안내문).
    refresh: True면 모두 다시 호출, 이름 집합이면 그 이름만 다시 호출(추가 호출을 최소로).
    """
    global _last_call
    cache = CACHE_DIR / f"{name}.json"
    again = refresh is True or (isinstance(refresh, set) and name in refresh)
    if cache.exists() and not again:
        return json.loads(cache.read_text(encoding="utf-8"))

    # 호출 간격 지키기
    wait = MIN_INTERVAL - (time.monotonic() - _last_call)
    if wait > 0:
        time.sleep(wait)

    query = urllib.parse.urlencode({"OC": oc, **params})
    url = f"{BASE}{endpoint}?{query}"
    try:
        with urllib.request.urlopen(url, timeout=30) as r:  # 기본 SSL 검증 사용
            raw = r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        # e의 문자열 표현에 URL이 들어가지 않도록 상태 코드만 쓴다
        raise SystemExit(f"[{name}] HTTP 오류 {e.code}") from None
    except urllib.error.URLError as e:
        raise SystemExit(f"[{name}] 연결 오류: {type(e.reason).__name__}") from None
    finally:
        _last_call = time.monotonic()

    try:
        data: Any = sanitize(json.loads(raw))
    except json.JSONDecodeError:
        # JSON이 아니면(오류 안내 HTML 등) 태그·스크립트를 걷어낸 뒤 앞부분만 가려서 남긴다.
        # (처음 버전은 태그째 300자를 잘라 HTML 머리말만 남아 안내문을 읽을 수 없었다)
        body = re.sub(r"<(script|style).*?</\1>", " ", raw, flags=re.S | re.I)
        body = html.unescape(re.sub(r"<[^>]+>", " ", body))
        data = {"_text": mask_oc_params(" ".join(body.split())[:300])}

    text = json.dumps(data, ensure_ascii=False, indent=1)
    assert_no_secret(text, oc)  # 저장 직전 마지막 검사
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache.write_text(text, encoding="utf-8")
    return data


def first_dict(data: Any) -> dict:
    """응답 최상위의 유일한 객체(예: {"LawSearch": {...}})를 꺼낸다. 모양을 모를 때 대비."""
    if isinstance(data, dict) and len(data) == 1:
        (v,) = data.values()
        if isinstance(v, dict):
            return v
    return data if isinstance(data, dict) else {}


def as_list(v: Any) -> list:
    """1건이면 dict, 여러 건이면 list로 오는 필드를 항상 list로 맞춘다."""
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def summarize_law(law_id: str, data: Any) -> dict:
    """법령 본문: 기본정보와 조문단위 구성을 요약한다 (조문 원문은 출력하지 않음)."""
    if "_text" in data:
        return {"법령ID(요청)": law_id, "응답": data["_text"]}
    body = data.get("법령", {})
    info = body.get("기본정보", {})
    units = as_list(body.get("조문", {}).get("조문단위"))
    kinds = Counter(u.get("조문여부") for u in units)
    deleted = sum(1 for u in units if "삭제" in str(u.get("조문내용", ""))[:40])
    return {
        "법령ID(요청)": law_id,
        "법령ID(응답)": info.get("법령ID"),
        "법령명_한글": info.get("법령명_한글"),
        "공포일자": info.get("공포일자"),
        "시행일자": info.get("시행일자"),
        "조문시행일자문자열": info.get("조문시행일자문자열"),
        "조문단위": len(units),
        "조문여부": dict(kinds),
        "삭제 표기 조문(추정)": deleted,
        "최상위 키": list(body.keys()),
    }


def summarize_search(data: Any) -> dict:
    """목록 응답: 총건수와 첫 항목의 필드 이름만 보여 준다."""
    if "_text" in data:
        return {"응답": data["_text"]}
    top = first_dict(data)
    items = next((as_list(v) for v in top.values() if isinstance(v, (list, dict))), [])
    return {
        "totalCnt": top.get("totalCnt"),
        "이번 페이지 건수": len(items),
        "항목 필드": list(items[0].keys()) if items else [],
        "_items": items,  # 다음 호출용 (출력에서는 뺀다)
    }


def summarize_detail(data: Any) -> dict:
    """결정문·판례 본문: 필드 이름과 각 필드의 글자 수만 (원문·신청인 값은 출력하지 않음)."""
    if "_text" in data:
        return {"응답": data["_text"]}
    top = first_dict(data)
    inner = next((v for v in top.values() if isinstance(v, dict)), top)
    return {
        "최상위 키": list(data.keys()) if isinstance(data, dict) else [],
        "필드(글자 수)": {k: len(str(v)) for k, v in inner.items()},
    }


def show(title: str, summary: dict) -> None:
    printable = {k: v for k, v in summary.items() if not k.startswith("_")}
    print(f"\n== {title}")
    print(json.dumps(printable, ensure_ascii=False, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description="데이터 출처 재검증 (이슈 #3)")
    ap.add_argument("--refresh", action="store_true", help="캐시 무시하고 모두 다시 호출")
    ap.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="NAME",
        help="이 캐시 이름만 다시 호출 (예: --only eflaw_011357, 여러 번 지정 가능)",
    )
    args = ap.parse_args()
    oc = get_oc()
    r: bool | set[str] = True if args.refresh else set(args.only)

    # 1. 법령 본문 3개 (법령ID 고정)
    for law_id in LAW_IDS:
        d = call(
            oc, "lawService.do", {"target": "law", "ID": law_id, "type": "JSON"}, f"law_{law_id}", r
        )
        show(f"법령 본문 ID={law_id}", summarize_law(law_id, d))

    # 2. 법령 목록 1회
    d = call(
        oc,
        "lawSearch.do",
        {"target": "law", "type": "JSON", "query": "개인정보 보호법", "display": "5"},
        "law_search",
        r,
    )
    s = summarize_search(d)
    s["항목(법령ID, 이름)"] = [(i.get("법령ID"), i.get("법령명한글")) for i in s["_items"]]
    show("법령 목록 query=개인정보 보호법", s)

    # 3. PIPC 결정문 목록 + 본문 1건
    d = call(
        oc,
        "lawSearch.do",
        {"target": "ppc", "type": "JSON", "search": "1", "query": "시정조치", "display": "100"},
        "ppc_search",
        r,
    )
    s = summarize_search(d)
    s["이번 페이지 안건명 종류"] = dict(Counter(i.get("안건명") for i in s["_items"]))
    show("PIPC 결정문 목록 search=1 query=시정조치 (1페이지)", s)
    ppc_id = next((i.get("결정문일련번호") for i in s["_items"] if i.get("결정문일련번호")), None)
    if ppc_id:
        d = call(
            oc,
            "lawService.do",
            {"target": "ppc", "ID": str(ppc_id), "type": "JSON"},
            "ppc_detail",
            r,
        )
        show(f"PIPC 결정문 본문 (일련번호 {ppc_id})", summarize_detail(d))

    # 4. 대법원 판례 목록 + 본문 1건
    d = call(
        oc,
        "lawSearch.do",
        {
            "target": "prec",
            "type": "JSON",
            "org": "400201",
            "JO": "개인정보 보호법",
            "display": "5",
        },
        "prec_search",
        r,
    )
    s = summarize_search(d)
    show("판례 목록 org=400201 JO=개인정보 보호법", s)
    prec_id = next((i.get("판례일련번호") for i in s["_items"] if i.get("판례일련번호")), None)
    if prec_id:
        d = call(
            oc,
            "lawService.do",
            {"target": "prec", "ID": str(prec_id), "type": "JSON"},
            "prec_detail",
            r,
        )
        show(f"판례 본문 (일련번호 {prec_id})", summarize_detail(d))

    # 5. 시행일 기준 법령(eflaw): 이전에는 "미신청" 오류였다
    d = call(
        oc, "lawService.do", {"target": "eflaw", "ID": "011357", "type": "JSON"}, "eflaw_011357", r
    )
    show("eflaw ID=011357 (이전: 미신청)", {"응답 요약": str(d)[:300]})

    # 6. 법령 연혁 목록(lsHistory): 가이드상 HTML 출력만 제공. 접근 가능 여부만 본다.
    d = call(
        oc,
        "lawSearch.do",
        {"target": "lsHistory", "type": "HTML", "query": "개인정보 보호법", "display": "5"},
        "lshistory_search",
        r,
    )
    show("lsHistory 목록 query=개인정보 보호법 (연혁 API 접근 여부)", {"응답 요약": str(d)[:300]})


if __name__ == "__main__":
    main()
