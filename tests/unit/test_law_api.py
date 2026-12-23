"""LawApiClient 테스트.

한 줄 요약:
    진짜 인터넷을 쓰지 않고, "가짜 서버 답"과 "가짜 시계"로 클라이언트의 동작을 확인한다.

왜 가짜를 쓰는가:
    - 진짜 법제처 서버를 부르면 느리고, 호출 횟수가 늘고, OC(인증키)가 필요하다.
    - 가짜를 쓰면 0.1초 안에 끝나고, 인터넷이 없어도 돌아가고, 오류 상황도 마음대로 만들 수 있다.
    - 테스트에 나오는 FAKE_OC는 진짜 키가 아니다. (진짜 키는 테스트에 절대 쓰지 않는다)

확인하는 것 (아래 테스트 이름과 대응):
    요청 주소 / 비밀값(OC·링크) 제거 / 캐시 / 요청 간격 / 오류 메시지에 주소 안 나옴 /
    안전하지 않은 파일 이름 거부 / SSL 검증 켜짐 / OC 없음 거부
"""

import json
import ssl
import urllib.error
from email.message import Message

import pytest

from compliance_assistant.ingest.law_api import (
    LawApiClient,
    LawApiError,
    make_ssl_context,
    oc_from_env,
)

FAKE_OC = "fake-oc-value"  # 진짜 OC가 아닌 시험용 문자열


# ---- 테스트용 가짜 도구 2개 -------------------------------------------------------


class FakeFetch:
    """진짜 인터넷 호출을 흉내 내는 가짜 함수.

    - 미리 정해 둔 답(responses)을 순서대로 하나씩 돌려준다. (첫 호출엔 첫 답, 둘째 호출엔 둘째 답)
    - 답 대신 오류 객체를 넣어 두면, 그 오류를 일부러 일으킨다. (서버 오류 상황 재현)
    - 어떤 주소로 호출했는지 urls에 기록해 두어서, 테스트에서 주소를 검사할 수 있다.

    클라이언트는 fetch(url, context, timeout) 모양으로 부르므로 __call__을 같은 모양으로 만든다.
    (context, timeout은 이 가짜에서는 쓰지 않는다.)
    """

    def __init__(self, responses):
        self.responses = list(responses)
        self.urls: list[str] = []

    def __call__(self, url, context, timeout):
        self.urls.append(url)
        r = self.responses.pop(0)  # 맨 앞의 답을 꺼낸다
        if isinstance(r, Exception):
            raise r  # 오류를 넣어 뒀다면 던진다
        return r


class FakeClock:
    """진짜 시계 대신 쓰는 가짜 시계. 실제로는 기다리지 않는다.

    - now: 지금 시각(초). 우리가 직접 바꿀 수 있다.
    - sleep(s)을 부르면 진짜로 쉬지 않는다. "s초 쉬려고 했다"고 기록(slept)하고,
      시각만 s초 앞으로 보낸다.
    그래서 "1.1초 간격"을 확인하는 테스트도 순식간에 끝난다.
    """

    def __init__(self, start=100.0):
        self.now = start
        self.slept: list[float] = []  # 쉬려고 했던 시간들의 기록

    def clock(self):
        return self.now

    def sleep(self, s):
        self.slept.append(s)
        self.now += s


# ---- 테스트를 쉽게 쓰기 위한 준비 함수 ----------------------------------------------


def _law_json(law_id="011357"):
    """법제처가 줄 법한 가짜 법령 응답(JSON 글자)을 만든다.

    일부러 OC가 들어 있는 링크를 두 군데에 넣어 둔다.
      - "법령상세링크" 필드: 필드째 지워져야 한다
      - "비고" 필드 문장 속 주소: 필드는 남고 OC 부분만 가려져야 한다
    """
    link = f"/DRF/lawService.do?OC={FAKE_OC}&target=law&ID={law_id}&type=HTML"
    return json.dumps(
        {"법령": {"기본정보": {"법령ID": law_id, "법령상세링크": link}, "비고": f"주소 {link}"}},
        ensure_ascii=False,
    )


def _client(tmp_path, responses, clock=None):
    """가짜 도구를 끼운 클라이언트를 만든다. (클라이언트, 가짜 fetch, 가짜 시계)를 돌려준다.

    tmp_path: pytest가 테스트마다 새로 만들어 주는 임시 폴더. 캐시 파일이 여기에 저장되고,
              테스트가 끝나면 사라지므로 실제 data/ 폴더를 건드리지 않는다.
    """
    fetch = FakeFetch(responses)
    c = clock or FakeClock()
    client = LawApiClient(FAKE_OC, tmp_path, fetch=fetch, clock=c.clock, sleep=c.sleep)
    return client, fetch, c


# ---- 요청 주소 ---------------------------------------------------------------------


def test_law_body_uses_fixed_id_and_json(tmp_path):
    """본문 요청이 "법령ID로 고정, JSON 형식, 본문 창구"로 만들어지는지 확인."""
    client, fetch, _ = _client(tmp_path, [_law_json()])
    client.law_body("011357")
    url = fetch.urls[0]  # 클라이언트가 실제로 만든 요청 주소
    assert url.startswith("https://www.law.go.kr/DRF/lawService.do?")
    assert "target=law" in url and "ID=011357" in url and "type=JSON" in url


def test_versions_request_params(tmp_path):
    """버전 목록 요청이 올바른 변수로 만들어지는지 확인.

    nw=1,2,3 에서 쉼표가 주소에서는 %2C로 바뀌어 들어가므로 그 형태로 검사한다.
    """
    client, fetch, _ = _client(tmp_path, [json.dumps({"LawSearch": {"totalCnt": "0"}})])
    client.law_versions("011357")
    url = fetch.urls[0]
    assert "target=eflaw" in url and "LID=011357" in url and "nw=1%2C2%2C3" in url


# ---- 비밀값(OC, 링크) 제거 ---------------------------------------------------------


def test_response_and_cache_have_no_link_or_oc(tmp_path):
    """돌려주는 결과와 저장된 캐시 파일 양쪽에서 링크 필드와 OC가 사라졌는지 확인."""
    client, _, _ = _client(tmp_path, [_law_json()])
    data = client.law_body("011357")
    assert "법령상세링크" not in data["법령"]["기본정보"]  # 링크 필드는 통째로 삭제
    cached = (tmp_path / "law_011357.json").read_text(encoding="utf-8")
    assert FAKE_OC not in cached  # 저장된 파일에 OC가 없다
    assert FAKE_OC not in json.dumps(data, ensure_ascii=False)  # 반환값에도 없다


# ---- 캐시 --------------------------------------------------------------------------


def test_cache_hit_skips_network(tmp_path):
    """같은 요청을 두 번 하면, 두 번째는 인터넷을 부르지 않고 파일에서 읽는지 확인."""
    client, fetch, _ = _client(tmp_path, [_law_json()])  # 답은 1개만 준비
    client.law_body("011357")
    client.law_body("011357")  # 두 번째는 캐시에서. 만약 인터넷을 또 부르면 답이 없어 오류가 난다
    assert len(fetch.urls) == 1 and client.calls == 1


def test_refresh_calls_again(tmp_path):
    """refresh=True를 주면 캐시가 있어도 다시 호출하는지 확인."""
    client, fetch, _ = _client(tmp_path, [_law_json(), _law_json()])  # 답 2개 준비
    client.law_body("011357")
    client.law_body("011357", refresh=True)
    assert len(fetch.urls) == 2


# ---- 요청 간격 ---------------------------------------------------------------------


def test_min_interval_between_calls(tmp_path):
    """직전 요청에서 0.2초만 지났다면, 모자란 0.9초(= 1.1 - 0.2)를 쉬는지 확인.

    서로 다른 법령ID로 요청하는 이유: 같은 ID면 두 번째가 캐시로 처리되어 기다릴 일이 없다.
    """
    client, _, clock = _client(tmp_path, [_law_json("011357"), _law_json("014820")])
    client.law_body("011357")
    clock.now += 0.2  # 시계를 0.2초 앞으로 보낸다
    client.law_body("014820")
    # approx: 소수 계산의 아주 작은 오차는 같은 값으로 본다
    assert clock.slept == [pytest.approx(0.9)]


def test_no_sleep_before_first_call(tmp_path):
    """첫 요청은 비교할 "이전 요청"이 없으므로 기다리지 않는지 확인."""
    client, _, clock = _client(tmp_path, [_law_json()])
    client.law_body("011357")
    assert clock.slept == []


# ---- 오류 상황: 오류 메시지에 주소(OC)가 새지 않아야 한다 ------------------------------


def test_non_json_response_raises_without_oc_and_is_not_cached(tmp_path):
    """서버가 JSON 대신 "신청 안 한 API" 안내 웹페이지를 준 경우를 확인.

    기대하는 동작 3가지: ① 오류를 낸다 ② 안내문의 핵심 글이 오류 메시지에 보인다
                      ③ OC는 가려져 있고, 이 실패 응답이 캐시 파일로 저장되지 않는다
    """
    page = f"<html><body>미신청된 목록/본문에 대한 접근입니다 ?OC={FAKE_OC}</body></html>"
    client, _, _ = _client(tmp_path, [page])
    with pytest.raises(LawApiError) as exc:  # 이 줄 안에서 LawApiError가 나야 통과
        client.law_body("011357")
    assert "미신청" in str(exc.value)
    assert FAKE_OC not in str(exc.value)
    assert not (tmp_path / "law_011357.json").exists()  # 실패 응답은 저장하지 않는다


def test_http_error_message_has_no_url(tmp_path):
    """서버가 500 오류를 준 경우, 오류 메시지에 주소(= OC)가 없는지 확인.

    진짜 HTTPError에는 요청 주소가 들어 있다. 그 주소에 OC가 있으므로 새 오류에서는 빠져야 한다.
    """
    url = f"https://www.law.go.kr/DRF/lawService.do?OC={FAKE_OC}"
    err = urllib.error.HTTPError(url, 500, "server error", Message(), None)
    client, _, _ = _client(tmp_path, [err])
    with pytest.raises(LawApiError) as exc:
        client.law_body("011357")
    assert "500" in str(exc.value)  # 상태 코드는 알려 준다
    assert FAKE_OC not in str(exc.value)
    # `from None`으로 원래 오류와의 연결을 끊었는지 확인한다.
    # 연결이 남아 있으면 오류 화면(traceback)에 주소가 그대로 찍힌다.
    assert exc.value.__cause__ is None


def test_url_error_message_has_no_url(tmp_path):
    """서버에 연결 자체가 안 된 경우, 메시지에 "오류 종류"만 나오는지 확인."""
    client, _, _ = _client(tmp_path, [urllib.error.URLError(ConnectionRefusedError())])
    with pytest.raises(LawApiError) as exc:
        client.law_body("011357")
    assert "ConnectionRefusedError" in str(exc.value)


# ---- 안전 장치 ---------------------------------------------------------------------


def test_unsafe_cache_name_rejected(tmp_path):
    """캐시 이름에 "../" 같은 경로 조작 문자가 있으면 거부하는지 확인.

    거부하지 않으면 임시 폴더 밖의 엉뚱한 위치에 파일이 써질 수 있다.
    """
    client, _, _ = _client(tmp_path, [])
    with pytest.raises(ValueError):
        client.get("lawService.do", {}, cache_name="../escape")


def test_ssl_context_verifies_certificates():
    """SSL 설정이 "인증서 필수, 서버 이름 확인"으로 켜져 있는지 확인.

    "인증서 검증을 끄지 않는다"는 규칙을 이 테스트가 코드로 지켜 준다.
    누가 실수로 검증을 끄면 이 테스트가 실패한다.
    """
    ctx = make_ssl_context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True


# ---- OC 준비 ------------------------------------------------------------------------


def test_oc_from_env_missing(monkeypatch):
    """환경변수에 OC가 없으면 오류가 나는지 확인.

    monkeypatch: 이 테스트 안에서만 환경변수를 임시로 바꿨다가, 끝나면 원래대로 돌려놓는 도구.
    (raising=False: 원래 없어도 오류 없이 넘어간다)
    """
    monkeypatch.delenv("LAW_API_OC", raising=False)
    with pytest.raises(LawApiError):
        oc_from_env()


def test_empty_oc_rejected(tmp_path):
    """OC가 빈 문자열이면 클라이언트를 만들 때부터 거부하는지 확인."""
    with pytest.raises(LawApiError):
        LawApiClient("", tmp_path)
