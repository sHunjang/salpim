"""law_collect 테스트.

한 줄 요약:
    가짜 법제처 서버를 만들어 두고, 수집 결과(manifest)가 올바르게 만들어지는지 확인한다.

여기서 확인하는 것:
    manifest 내용 / 파일 지문(해시)의 변화 / 잘린 목록 경고 / 이름 불일치 경고 /
    응답 모양이 달라도 멈추지 않음 / manifest에 OC가 없음 / 미리보기(dry-run) 계산

진짜 서버는 부르지 않는다. 진짜 클라이언트(LawApiClient)에 가짜 "인터넷 호출 함수"만 끼운다.
그래서 캐시 파일 저장, 해시 계산 같은 파일 처리는 진짜 코드가 그대로 동작한다.
테스트의 FAKE_OC는 진짜 키가 아니다.
"""

import json
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import pytest

from compliance_assistant.ingest.law_api import LawApiClient
from compliance_assistant.ingest.law_collect import (
    BODY_FILE,
    VERSIONS_FILE,
    collect,
    file_sha256,
    find_items,
    plan_calls,
    to_int,
    write_manifest,
)

FAKE_OC = "fake-oc-value"  # 진짜 OC가 아닌 시험용 문자열
NOW = datetime(2026, 12, 23, 9, 0, 0, tzinfo=UTC)  # 테스트에서 고정해서 쓰는 "지금 시각"
LAWS = {"011357": "가짜 법령 A", "014820": "가짜 법령 B"}  # 테스트용 법령 2개


# ---- 가짜 서버 ----------------------------------------------------------------------


def body_json(law_id, name, units=3):
    """가짜 법령 본문 응답. 일부러 OC가 든 링크를 넣어 둔다 (제거되는지 보려고)."""
    link = f"/DRF/lawService.do?OC={FAKE_OC}&ID={law_id}"
    return json.dumps(
        {
            "법령": {
                "기본정보": {
                    "법령ID": law_id,
                    "법령명_한글": name,
                    "공포번호": "21445",
                    "공포일자": "20260310",
                    "시행일자": "20260911",
                    "조문시행일자문자열": None,
                    "법령상세링크": link,
                },
                "조문": {
                    "조문단위": [
                        {"조문여부": "전문" if i == 0 else "조문", "조문내용": f"내용{i}"}
                        for i in range(units)
                    ]
                },
            }
        },
        ensure_ascii=False,
    )


def versions_json(total, returned):
    """가짜 버전 목록 응답. total은 서버가 말하는 전체 건수, returned는 실제로 담은 건수."""
    items = [
        {
            "법령일련번호": str(1000 + i),
            "공포번호": str(20000 + i),
            "공포일자": f"2026010{i + 1}",
            "시행일자": f"2026020{i + 1}",
            "현행연혁코드": "현행" if i == 0 else "연혁",
            "제개정구분명": "일부개정",
            "법령ID": "011357",
        }
        for i in range(returned)
    ]
    return json.dumps({"LawSearch": {"totalCnt": str(total), "law": items}}, ensure_ascii=False)


class FakeServer:
    """주소를 보고 "본문 요청이면 본문, 목록 요청이면 목록"을 돌려주는 가짜 법제처 서버.

    names: {법령ID: 이름}. bodies: 법령ID별로 본문 글자를 직접 지정하고 싶을 때(선택).
    호출된 주소는 urls에 기록한다.
    클라이언트는 fetch(url, context, timeout) 모양으로 부르므로 __call__을 같은 모양으로 만든다.
    (context, timeout은 쓰지 않지만 모양을 맞추려고 받는다)
    """

    def __init__(self, names, *, body_units=3, total=2, returned=2, bodies=None):
        self.names = names
        self.body_units = body_units
        self.total = total
        self.returned = returned
        self.bodies = bodies or {}
        self.urls: list[str] = []

    def __call__(self, url, context, timeout):
        self.urls.append(url)
        q = parse_qs(urlparse(url).query)  # 주소의 ?뒤 변수들을 dict로 푼다
        if q["target"] == ["law"]:  # 본문 요청
            law_id = q["ID"][0]
            if law_id in self.bodies:
                return self.bodies[law_id]
            return body_json(law_id, self.names[law_id], self.body_units)
        return versions_json(self.total, self.returned)  # target=eflaw (버전 목록 요청)


def make_fetch(names, **options):
    """FakeServer를 만든다. options에 body_units, total, returned, bodies를 줄 수 있다."""
    return FakeServer(names, **options)


def make_client(tmp_path, fetch):
    """간격 대기를 없앤(min_interval=0) 클라이언트. 테스트가 느려지지 않게 한다."""
    return LawApiClient(FAKE_OC, tmp_path, min_interval=0, fetch=fetch)


# ---- manifest 내용 -----------------------------------------------------------------


def test_manifest_summarizes_each_law(tmp_path):
    """법령마다 공포번호·시행일·조문 수·버전 건수가 manifest에 담기는지 확인."""
    client = make_client(tmp_path, make_fetch(LAWS))
    m = collect(client, LAWS, NOW, with_versions=True)

    assert m["generated_at"] == "2026-12-23T09:00:00+00:00"
    assert m["calls_this_run"] == 4  # 법령 2개 × (본문 1 + 버전 목록 1)
    first = m["laws"][0]
    assert first["law_id"] == "011357"
    assert first["body"]["promulgation_no"] == "21445"
    assert first["body"]["effective_date"] == "20260911"  # 날짜는 받은 글자 그대로
    assert first["body"]["article_units"] == 3
    assert first["body"]["article_unit_kinds"] == {"전문": 1, "조문": 2}
    assert first["versions"]["total_count"] == 2
    assert first["versions"]["returned_count"] == 2
    assert first["versions"]["truncated"] is False
    assert first["warnings"] == []  # 문제가 없으면 경고도 없다


def test_default_skips_versions_and_says_so(tmp_path):
    """기본 실행은 버전 목록을 부르지 않고, manifest에 "받지 않음"이라고 사실대로 적는지 확인.

    버전 목록 요청이 실제 서버에서 404/시간 초과였기 때문에(2026-12-23) 기본에서 뺐다.
    """
    fetch = make_fetch(LAWS)
    client = make_client(tmp_path, fetch)
    m = collect(client, LAWS, NOW)  # with_versions를 주지 않음 = 기본
    assert m["calls_this_run"] == 2  # 법령 2개 × 본문 1번뿐
    assert all("target=eflaw" not in u for u in fetch.urls)  # 버전 목록 요청이 없었다
    versions = m["laws"][0]["versions"]
    assert versions["collected"] is False
    assert "받지 않음" in versions["reason"]
    assert m["laws"][0]["warnings"] == []  # 받지 않은 것은 문제(경고)가 아니라 선택이다
    assert not (tmp_path / VERSIONS_FILE.format(law_id="011357")).exists()


def test_second_run_uses_cache_and_calls_zero(tmp_path):
    """두 번째 실행은 캐시를 쓰므로 서버를 한 번도 부르지 않는지 확인."""
    fetch = make_fetch(LAWS)
    client = make_client(tmp_path, fetch)
    collect(client, LAWS, NOW, with_versions=True)
    again = collect(client, LAWS, NOW, with_versions=True)
    assert again["calls_this_run"] == 0
    assert len(fetch.urls) == 4  # 처음 4번이 전부


# ---- 해시(내용의 지문) -------------------------------------------------------------


def test_same_content_same_hash_and_changed_content_changes_hash(tmp_path):
    """같은 내용이면 지문이 같고, 내용이 바뀌면 지문이 달라지는지 확인.

    "건수가 같아도 내용이 바뀌었는지"를 알아내는 것이 해시를 남기는 목적이다.
    """
    one = {"011357": "가짜 법령 A"}
    a = collect(make_client(tmp_path / "a", make_fetch(one)), one, NOW)
    b = collect(make_client(tmp_path / "b", make_fetch(one)), one, NOW)  # 같은 내용
    c = collect(
        make_client(tmp_path / "c", make_fetch(one, body_units=4)), one, NOW
    )  # 조문 1개 추가

    sha_a = a["laws"][0]["body"]["sha256"]
    assert sha_a == b["laws"][0]["body"]["sha256"]
    assert sha_a != c["laws"][0]["body"]["sha256"]


def test_manifest_hash_matches_saved_file(tmp_path):
    """manifest의 해시가 실제로 저장된 파일의 지문과 같은지 확인."""
    one = {"011357": "가짜 법령 A"}
    client = make_client(tmp_path, make_fetch(one))
    m = collect(client, one, NOW, with_versions=True)
    saved = tmp_path / BODY_FILE.format(law_id="011357")
    assert m["laws"][0]["body"]["sha256"] == file_sha256(saved)
    assert (tmp_path / VERSIONS_FILE.format(law_id="011357")).exists()


# ---- 경고: 이상한 점은 멈추지 않고 알려 준다 ----------------------------------------


def test_truncated_versions_warns(tmp_path):
    """전체 150건인데 100건만 받았다면 "잘렸다"고 경고하는지 확인."""
    one = {"011357": "가짜 법령 A"}
    client = make_client(tmp_path, make_fetch(one, total=150, returned=3))
    entry = collect(client, one, NOW, with_versions=True)["laws"][0]
    assert entry["versions"]["truncated"] is True
    assert any("잘렸습니다" in w for w in entry["warnings"])


def test_name_mismatch_warns(tmp_path):
    """받은 법령 이름이 예상과 다르면(법령ID가 잘못됐을 가능성) 경고하는지 확인."""
    client = make_client(tmp_path, make_fetch({"011357": "전혀 다른 이름"}))
    entry = collect(client, {"011357": "예상한 이름"}, NOW)["laws"][0]
    assert any("법령명" in w for w in entry["warnings"])


def test_empty_versions_warns(tmp_path):
    """버전 목록이 비어 있으면(요청 변수가 거부됐을 가능성) 경고하는지 확인."""
    one = {"011357": "가짜 법령 A"}
    client = make_client(tmp_path, make_fetch(one, total=0, returned=0))
    entry = collect(client, one, NOW, with_versions=True)["laws"][0]
    assert any("비어 있습니다" in w for w in entry["warnings"])


def test_unexpected_body_shape_does_not_crash(tmp_path):
    """본문 응답 모양이 예상과 달라도 멈추지 않고 "조문단위 0건" 경고를 남기는지 확인."""
    one = {"011357": "가짜 법령 A"}
    weird = {"011357": json.dumps({"뜻밖의": "모양"})}
    client = make_client(tmp_path, make_fetch(one, bodies=weird))
    entry = collect(client, one, NOW)["laws"][0]
    assert entry["body"]["article_units"] == 0
    assert any("조문단위가 0건" in w for w in entry["warnings"])


# ---- 도우미 함수 -------------------------------------------------------------------


def test_find_items_handles_single_dict_item():
    """결과가 1건이면 리스트가 아니라 dict 하나로 오는데, 그것도 항목으로 찾는지 확인."""
    data = {"LawSearch": {"totalCnt": "1", "law": {"법령ID": "011357"}}}
    total, items = find_items(data)
    assert total == 1 and items == [{"법령ID": "011357"}]


def test_to_int():
    """숫자 글자는 숫자로, 그 밖의 값은 None으로 바꾸는지 확인."""
    assert to_int("920") == 920
    assert to_int(" 7 ") == 7
    assert to_int(None) is None
    assert to_int("많음") is None


# ---- 저장과 OC -----------------------------------------------------------------------


def test_manifest_file_has_no_oc(tmp_path):
    """저장된 manifest 파일과 법령 저장 파일 어디에도 OC가 없는지 확인.

    가짜 본문에는 OC가 든 링크를 일부러 넣어 뒀고, 클라이언트가 그것을 지웠어야 한다.
    """
    client = make_client(tmp_path, make_fetch(LAWS))
    m = collect(client, LAWS, NOW, with_versions=True)
    path = tmp_path / "manifest.json"
    write_manifest(m, path, FAKE_OC)
    for f in tmp_path.glob("*.json"):  # manifest + 저장된 본문·목록 파일 전부
        assert FAKE_OC not in f.read_text(encoding="utf-8"), f.name


def test_write_manifest_refuses_when_oc_present(tmp_path):
    """manifest에 OC가 섞여 있으면 저장을 거부하는지 확인 (마지막 안전 검사가 동작하는지)."""
    with pytest.raises(RuntimeError):
        write_manifest({"note": f"실수로 들어간 {FAKE_OC}"}, tmp_path / "m.json", FAKE_OC)
    assert not (tmp_path / "m.json").exists()  # 저장되지 않았다


# ---- 미리보기 ------------------------------------------------------------------------


def test_plan_calls_marks_cached_files(tmp_path):
    """캐시가 있는 파일은 "부르지 않음", 없는 파일은 "부름"으로 계산하는지 확인."""
    (tmp_path / BODY_FILE.format(law_id="011357")).write_text("{}", encoding="utf-8")
    plan = dict(plan_calls(tmp_path, LAWS))
    assert plan["law_011357.json"] is False  # 이미 있음 → 부르지 않는다
    assert plan["law_014820.json"] is True  # 없음 → 부른다
    assert "versions_011357.json" not in plan  # 기본은 버전 목록을 계획에 넣지 않는다
    # with_versions=True면 버전 목록도 계획에 들어간다
    with_v = dict(plan_calls(tmp_path, LAWS, with_versions=True))
    assert with_v["versions_011357.json"] is True
    # refresh면 캐시가 있어도 전부 다시 부른다
    assert all(dict(plan_calls(tmp_path, LAWS, refresh=True)).values())
