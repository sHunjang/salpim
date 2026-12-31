"""법령 3개를 수집하고, "무엇을 언제 받았는지" 기록(manifest)을 만드는 모듈.

한 줄 요약:
    법령ID 3개의 본문과 버전 목록을 받아 저장하고, 그 내용을 요약한 영수증(manifest)을 남긴다.

manifest가 왜 필요한가 (영수증 비유):
    "개인정보 보호법을 받았다"만으로는 나중에 알 수 없는 것이 많다.
      - 언제 받았나? 몇 번 개정본인가(공포번호)? 언제부터 시행인가?
      - 다음에 다시 받았을 때 내용이 바뀌었나? → 파일의 해시값(지문)으로 비교한다.
      - 버전 목록이 너무 길어서 중간에 잘리지 않았나?
    건수(918 → 920)만 보면 무엇이 바뀌었는지 알 수 없어서, 내용의 지문을 함께 남긴다.

이 파일의 구성 (위에서 아래로 읽으면 된다):
    1. 설정값            : 수집할 법령 3개, 저장 이름
    2. 작은 도우미       : 해시 계산, 숫자 변환, 응답에서 목록 찾기
    3. 요약 함수         : 본문 요약, 버전 목록 요약
    4. 법령 1개 기록 만들기 : build_law_entry
    5. 전체 실행         : collect (실제로 요청을 보내는 곳)
    6. 저장·미리보기     : write_manifest, plan_calls

네트워크를 직접 부르는 코드는 collect 하나뿐이고, 나머지는 받은 데이터만 다루는 계산 함수라서
가짜 데이터로 쉽게 테스트할 수 있다.

주의: 날짜(시행일 등)는 API가 준 글자 그대로 저장한다. 비교가 필요하면 날짜로 바꿔서 비교한다.
(`2026.9.9.`와 `2026.11.25.`를 글자로 비교하면 순서가 틀리게 나온다)
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from compliance_assistant.ingest.law_api import BASE_URL, LawApiClient
from compliance_assistant.ingest.redact import assert_no_secret

# ---- 1. 설정값 -------------------------------------------------------------------

# 수집할 법령 3개. 이름 검색은 쓰지 않고 법령ID로 고정한다. (.claude/rules/data-ingest.md)
# 이름은 "받은 응답이 정말 이 법령이 맞는지" 대조하는 용도다. (ID가 잘못 바뀌었을 때 알아챈다)
LAW_IDS: dict[str, str] = {
    "011357": "개인정보 보호법",
    "014820": "인공지능 발전과 신뢰 기반 조성 등에 관한 기본법",
    "015032": "인공지능 발전과 신뢰 기반 조성 등에 관한 기본법 시행령",
}

MANIFEST_NAME = "manifest.json"

# 저장 파일 이름 규칙. law_api.py의 law_body / law_versions가 쓰는 cache_name과 같아야 한다.
# (달라지면 해시를 계산할 파일을 못 찾아서 테스트가 실패하므로 바로 알 수 있다)
BODY_FILE = "law_{law_id}.json"
VERSIONS_FILE = "versions_{law_id}.json"

# 버전 목록을 받지 않았을 때 manifest에 적는 이유 (거짓 없이 사실대로 남긴다)
VERSIONS_SKIPPED_REASON = (
    "받지 않음: eflaw 목록 요청(LID 지정)이 2026-12-23 시간 초과 후 404 (원인 미확인). "
    "--with-versions로 다시 시도할 수 있다"
)

# 버전 목록에서 manifest에 남길 항목. 값은 가공하지 않고 받은 그대로 둔다.
VERSION_FIELDS = (
    "법령일련번호",
    "공포번호",
    "공포일자",
    "시행일자",
    "현행연혁코드",
    "제개정구분명",
)


# ---- 2. 작은 도우미 --------------------------------------------------------------


def file_sha256(path: Path) -> str:
    """파일 내용의 "지문"(SHA-256)을 계산한다.

    내용이 한 글자라도 다르면 완전히 다른 값이 나온다. 같은 내용이면 항상 같은 값이다.
    큰 파일도 메모리를 아끼도록 1MB씩 잘라서 읽는다.
    """
    h = hashlib.sha256()
    with path.open("rb") as f:
        # iter(함수, 끝표시): 함수가 끝표시(빈 바이트 b"")를 줄 때까지 반복해서 읽는다
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def as_dict(v: Any) -> dict:
    """dict면 그대로, 아니면 빈 dict. (응답 모양이 예상과 달라도 오류로 멈추지 않게 한다)"""
    return v if isinstance(v, dict) else {}


def as_list(v: Any) -> list:
    """항목이 1개면 dict, 여러 개면 list로 오는 필드를 항상 list로 맞춘다."""
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def to_int(v: Any) -> int | None:
    """ "920" 같은 글자를 숫자로 바꾼다. 못 바꾸면 None(모름)을 돌려준다."""
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def find_items(data: dict) -> tuple[int | None, list[dict]]:
    """목록 응답에서 (전체 건수, 항목 리스트)를 찾는다.

    목록 응답의 겉모양: {"LawSearch": {"totalCnt": "3", "law": [ {...}, {...} ], ...}}
    바깥 이름("LawSearch")과 리스트 이름("law")은 API마다 달라질 수 있어서,
    이름을 외우지 않고 "겉껍질이 하나면 벗기고, dict들의 리스트를 찾는" 방식으로 찾는다.
    """
    top = data
    if len(data) == 1:  # 키가 하나뿐이면 그것이 겉껍질이다
        (only,) = data.values()
        if isinstance(only, dict):
            top = only

    total = to_int(top.get("totalCnt"))
    for value in top.values():
        if isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
            return total, value
        # 결과가 1건이면 리스트가 아니라 dict 하나로 온다 (법령ID가 있으면 항목으로 본다)
        if isinstance(value, dict) and "법령ID" in value:
            return total, [value]
    return total, []


# ---- 3. 요약 함수: 받은 응답에서 필요한 것만 뽑는다 -------------------------------


def summarize_body(data: dict) -> dict:
    """법령 본문 응답에서 manifest에 남길 정보를 뽑는다. (조문 내용 자체는 담지 않는다)"""
    body = as_dict(data.get("법령"))
    info = as_dict(body.get("기본정보"))
    units = as_list(as_dict(body.get("조문")).get("조문단위"))

    # 조문단위를 "전문"(장·절 제목)과 "조문"으로 나눠 센다
    kinds: dict[str, int] = {}
    for u in units:
        kind = str(as_dict(u).get("조문여부"))
        kinds[kind] = kinds.get(kind, 0) + 1

    return {
        "law_id_in_response": info.get("법령ID"),
        "law_name": info.get("법령명_한글"),
        "promulgation_no": info.get("공포번호"),  # 몇 번째 개정본인지 (예: 법률 제21445호)
        "promulgation_date": info.get("공포일자"),
        "effective_date": info.get("시행일자"),
        # 일부 조문만 시행일이 다를 때 "날짜:조문목록" 형태로 적혀 있다. 없으면 None
        "article_effective_dates": info.get("조문시행일자문자열"),
        "article_units": len(units),
        "article_unit_kinds": kinds,
    }


def summarize_versions(data: dict) -> dict:
    """버전 목록 응답을 요약한다: 전체 건수, 실제로 받은 건수, 잘렸는지, 항목별 핵심 정보."""
    total, items = find_items(data)
    versions = [{k: as_dict(it).get(k) for k in VERSION_FIELDS} for it in items]
    return {
        "total_count": total,  # 서버가 말한 전체 건수
        "returned_count": len(items),  # 이번에 실제로 받은 건수
        # 전체가 받은 것보다 많다면 한 번에 받는 최대치(display=100)에 걸려 잘린 것이다
        "truncated": total is not None and total > len(items),
        "versions": versions,
    }


# ---- 4. 법령 1개의 기록 만들기 ----------------------------------------------------


def build_law_entry(
    law_id: str,
    expected_name: str,
    body: dict,
    versions: dict | None,
    body_path: Path,
    versions_path: Path | None,
) -> dict:
    """법령 1개에 대한 manifest 항목을 만든다. 이상한 점은 warnings에 모아 둔다.

    경고만 남기고 멈추지는 않는다. 어떤 문제가 있었는지 사람이 읽고 판단하게 하려는 것이다.
    versions가 None이면 "버전 목록은 이번에 받지 않았다"는 뜻이다 (아래 collect 참고).
    """
    b = summarize_body(body)

    warnings: list[str] = []
    if b["law_id_in_response"] != law_id:
        warnings.append("응답의 법령ID가 요청한 법령ID와 다릅니다")
    if b["law_name"] != expected_name:
        warnings.append("응답의 법령명이 예상한 이름과 다릅니다")
    if b["article_units"] == 0:
        warnings.append("조문단위가 0건입니다 (응답 모양이 바뀌었을 수 있음)")

    # 버전 목록: 받았다면 요약하고, 받지 않았다면 "받지 않음"이라고 사실대로 적는다
    if versions is None or versions_path is None:
        versions_entry: dict = {"collected": False, "reason": VERSIONS_SKIPPED_REASON}
    else:
        v = summarize_versions(versions)
        if v["returned_count"] == 0:
            warnings.append("버전 목록이 비어 있습니다 (요청 변수나 응답 모양 확인 필요)")
        if v["truncated"]:
            total, got = v["total_count"], v["returned_count"]
            warnings.append(f"버전 목록이 잘렸습니다 (전체 {total}건 중 {got}건만 받음)")
        versions_entry = {
            "collected": True,
            **v,
            "file": versions_path.name,
            "sha256": file_sha256(versions_path),
            "saved_at": _mtime_utc(versions_path),
        }

    return {
        "law_id": law_id,
        "expected_name": expected_name,
        "body": {
            **b,
            "file": body_path.name,
            "sha256": file_sha256(body_path),
            # 파일을 저장한 시각(파일 수정 시각). 캐시를 재사용했다면 예전 시각이 나온다
            "saved_at": _mtime_utc(body_path),
        },
        "versions": versions_entry,
        "warnings": warnings,
    }


def _mtime_utc(path: Path) -> str:
    """파일을 마지막으로 저장한 시각을 UTC 글자로. (앞의 밑줄: 이 파일 안에서만 쓴다)"""
    return datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(timespec="seconds")


# ---- 5. 전체 실행: 여기서만 실제로 요청을 보낸다 ----------------------------------


def collect(
    client: LawApiClient,
    law_ids: dict[str, str],
    now: datetime,
    *,
    refresh: bool = False,
    with_versions: bool = False,
) -> dict:
    """법령마다 본문을 받고, 전체 manifest(dict)를 만들어 돌려준다.

    with_versions=True일 때만 버전 목록(연혁·시행예정·현행)도 받는다. 기본은 받지 않는다.
    이유: 버전 목록 요청(eflaw 목록 + LID)이 2026-12-23 실제 호출에서 시간 초과 후 404가 났다.
    원인을 모른 채 기본으로 켜 두면 실행마다 90초씩 헛기다리게 되므로, 원인을 찾을 때까지 끈다.

    now를 밖에서 받는 이유: 테스트에서 "지금 시각"을 고정해 결과를 예측하려는 것이다.
    저장(write_manifest)은 따로 둔다. 만드는 일과 저장하는 일을 나누면 각각 테스트하기 쉽다.
    """
    calls_before = client.calls  # 이번 실행에서 실제로 보낸 요청 수를 세려고 시작 값을 기억
    entries = []
    for law_id, name in law_ids.items():
        body = client.law_body(law_id, refresh=refresh)
        versions = client.law_versions(law_id, refresh=refresh) if with_versions else None
        entries.append(
            build_law_entry(
                law_id,
                name,
                body,
                versions,
                client.cache_dir / BODY_FILE.format(law_id=law_id),
                client.cache_dir / VERSIONS_FILE.format(law_id=law_id) if with_versions else None,
            )
        )
    return {
        "generated_at": now.isoformat(timespec="seconds"),  # 이 manifest를 만든 시각
        "source": BASE_URL,  # 호출 주소 (OC는 들어 있지 않다)
        "calls_this_run": client.calls - calls_before,  # 캐시를 썼다면 0
        "laws": entries,
    }


# ---- 6. 저장과 미리보기 ----------------------------------------------------------


def write_manifest(manifest: dict, path: Path, oc: str) -> None:
    """manifest를 파일로 저장한다. 저장 직전에 실제 OC 값이 섞여 있지 않은지 검사한다.

    manifest에는 OC가 들어갈 이유가 없지만, 같은 원칙("저장 전 마지막 검사")을 여기에도 적용한다.
    """
    text = json.dumps(manifest, ensure_ascii=False, indent=1)
    assert_no_secret(text, oc)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def plan_calls(
    cache_dir: Path,
    law_ids: dict[str, str],
    *,
    refresh: bool = False,
    with_versions: bool = False,
) -> list[tuple[str, bool]]:
    """네트워크를 부르지 않고 "무엇을 부를 예정인지" 미리 알려 준다 (--dry-run용).

    돌려주는 값: [(저장 파일 이름, 이번에 서버를 부를지 여부), ...]
    캐시 파일이 이미 있고 refresh가 아니면 서버를 부르지 않는다 (False).
    """
    plan = []
    for law_id in law_ids:
        for pattern in (BODY_FILE, VERSIONS_FILE) if with_versions else (BODY_FILE,):
            name = pattern.format(law_id=law_id)
            will_call = refresh or not (cache_dir / name).exists()
            plan.append((name, will_call))
    return plan


def utc_now() -> datetime:
    """지금 시각(UTC). 실행 스크립트가 collect에 넘길 값이다."""
    return datetime.now(UTC)
