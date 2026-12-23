"""법제처 국가법령정보 공동활용 Open API 클라이언트.

한 줄 요약:
    "법제처 서버에 법령 데이터를 달라고 요청하고, 받은 답을 안전하게 정리해서 돌려주는 도우미".

이 파일이 하는 일 (순서대로):
    1. 요청 주소(URL)를 만든다.                 → _call
    2. 서버에 너무 자주 요청하지 않게 기다린다.     → _call
    3. 요청을 보내고 답을 받는다.               → _call
    4. 받은 답에서 비밀값(OC)을 지운다.          → get (redact.py의 sanitize 사용)
    5. 한 번 받은 답은 파일로 저장해 둔다(캐시).  → get
       (같은 요청을 또 하지 않아도 되고, 법제처 서버에 부담도 덜 준다)

이슈 #3의 검증 스크립트에 흩어져 있던 코드를 모아서, 다른 곳에서도 가져다 쓸 수 있게 만들었다.
(#4 법령 수집, 2주차 결정례 수집이 이 클라이언트를 그대로 쓴다.)

꼭 지키는 규칙 (CLAUDE.md의 보안·데이터 규칙):
    - OC(인증키)는 환경변수에서만 받는다. 로그, 오류 메시지, 저장 파일에 절대 남기지 않는다.
      → 이 레포는 공개라서, OC가 한 번이라도 올라가면 바로 유출이다.
    - 받은 답은 "링크 필드 제거 → OC= 가림 → 실제 OC 값이 남았는지 검사"를 통과해야 저장·반환한다.
    - 요청 사이에 최소 1.1초를 쉰다. (법제처가 "단시간 과다 호출은 제한될 수 있다"고 안내함)
    - 성공한 JSON 응답만 캐시한다. (실패 응답을 저장하면 다음에도 계속 실패를 재사용하게 된다)
    - 인증서 검증을 끄지 않는다. (가짜 서버에 속지 않기 위한 안전장치)

테스트하기 쉽게 만든 이유:
    진짜 인터넷 호출(fetch)과 시계(clock, sleep)를 생성자로 바꿔 끼울 수 있게 했다.
    그래서 테스트에서는 가짜 응답을 쓰고, "1.1초 기다리기"도 실제로 기다리지 않고 확인한다.
"""

from __future__ import annotations

import html
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

from compliance_assistant.ingest.redact import assert_no_secret, mask_oc_params, sanitize

# ---- 설정값 ---------------------------------------------------------------------

BASE_URL = "https://www.law.go.kr/DRF/"  # 법제처 공식 가이드에 나온 호출 주소 (2026-12-21 확인)
DEFAULT_MIN_INTERVAL = 1.1  # 요청 사이 최소 대기(초). 규칙은 1초 이상이라 조금 여유를 둠
DEFAULT_TIMEOUT = 30  # 서버가 30초 안에 답이 없으면 포기(초)
OC_ENV_VAR = "LAW_API_OC"  # OC를 담아 둘 환경변수 이름 (값은 .env에만 있다)

# 캐시 파일 이름에 허용하는 문자: 영문, 숫자, _ . - 만.
# "../../아무파일" 같은 이름으로 엉뚱한 폴더에 파일이 써지는 것을 막는다.
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")

# "인터넷 호출 함수"의 모양을 이름 붙여 둔 것 (타입 힌트용).
# 입력: (주소, SSL 설정, 제한시간)  →  출력: 서버가 준 글자(문자열)
# 테스트에서는 이 모양만 맞추면 가짜 함수로 바꿔 끼울 수 있다.
Fetch = Callable[[str, ssl.SSLContext, float], str]


class LawApiError(Exception):
    """이 모듈에서 나는 모든 오류.

    중요: 오류 메시지에 주소(URL)나 OC를 넣지 않는다.
    이유: 요청 주소 안에 OC가 들어 있어서, 주소가 오류 메시지에 찍히면 곧 OC 유출이다.
    """


# ---- 작은 도우미 함수들 -----------------------------------------------------------


def oc_from_env(var: str = OC_ENV_VAR) -> str:
    """환경변수에서 OC를 꺼낸다. 없으면 오류를 낸다 (값은 보여주지 않고 안내만 한다).

    `.env` 파일을 이 코드가 직접 열지는 않는다.
    실행할 때 `uv run --env-file .env ...`라고 하면 uv가 대신 읽어서 환경변수로 넘겨준다.
    """
    oc = os.environ.get(var, "").strip()  # .strip(): 실수로 붙은 앞뒤 공백 제거
    if not oc:
        raise LawApiError(f"{var} 환경변수가 없습니다. `uv run --env-file .env ...`로 실행하세요.")
    return oc


def make_ssl_context() -> ssl.SSLContext:
    """인증서를 꼭 확인하는 안전한 접속 설정을 만든다.

    비유: 택배 기사가 신분증을 확인하고 물건을 받는 것. 가짜 서버에 속아 정보를 넘기지 않게 한다.

    굳이 함수로 따로 만든 이유:
        "검증을 끄지 않는다"는 규칙을 테스트로 증명하기 위해서다. (test_ssl_context_verifies_...)
    인증서 목록은 컴퓨터(OpenSSL)의 기본 위치를 쓴다. 이 맥에서는 /private/etc/ssl/cert.pem.
    회사 프록시처럼 특수한 환경에서 실패하면 그때 truststore 도입을 검토한다 (tech-decisions).
    """
    return ssl.create_default_context()


def _urlopen_fetch(url: str, context: ssl.SSLContext, timeout: float) -> str:
    """진짜로 인터넷에 요청을 보내고, 받은 글자를 돌려준다.

    이 함수는 일부러 아주 짧게 만들었다. 테스트에서는 이 자리에 가짜 함수를 끼워 넣는다.
    errors="replace": 깨진 글자가 섞여 있어도 오류로 멈추지 않고 대체 문자로 바꾼다.
    """
    with urllib.request.urlopen(url, timeout=timeout, context=context) as r:
        return r.read().decode("utf-8", errors="replace")


def html_to_text(raw: str, limit: int = 300) -> str:
    """HTML로 온 오류 안내문을 사람이 읽을 수 있는 짧은 글로 바꾼다.

    왜 필요한가: 서버가 "신청하지 않은 API입니다" 같은 안내를 JSON이 아니라 HTML 웹페이지로 준다.
    태그(<html>, <meta> ...)를 그대로 둔 채 앞 300자만 자르면 태그만 남아서 내용을 읽을 수 없었다.
    (trouble-shooting 2026-12-21). 그래서 태그를 먼저 지우고 글자만 남긴 뒤 자른다.
    """
    # 1) <script>, <style> 덩어리는 내용까지 통째로 지운다
    body = re.sub(r"<(script|style).*?</\1>", " ", raw, flags=re.S | re.I)
    # 2) 나머지 태그(<...>)를 지우고, &amp; 같은 특수 표기를 원래 글자로 되돌린다
    body = html.unescape(re.sub(r"<[^>]+>", " ", body))
    # 3) 여러 칸 공백/줄바꿈을 한 칸으로 줄이고 앞부분만 자른다
    return " ".join(body.split())[:limit]


# ---- 클라이언트 본체 --------------------------------------------------------------


class LawApiClient:
    """법제처 API를 호출하는 도우미. 캐시, 대기, 비밀값 제거를 알아서 처리한다.

    사용 예 (실제 실행은 scripts/collect_laws.py에서):
        client = LawApiClient(oc, Path("data/raw/laws"))
        body = client.law_body("011357")      # 개인정보 보호법 본문
        vers = client.law_versions("011357")  # 이 법의 버전(연혁·시행예정·현행) 목록
    """

    def __init__(
        self,
        oc: str,
        cache_dir: Path,
        *,  # 이 별 아래 인자들은 이름을 붙여서만 넘길 수 있다 (실수 방지)
        min_interval: float = DEFAULT_MIN_INTERVAL,
        timeout: float = DEFAULT_TIMEOUT,
        # 아래 3개는 평소엔 건드리지 않는다. 테스트에서 가짜로 바꿔 끼우는 자리다.
        fetch: Fetch | None = None,  # 인터넷 호출 함수 (기본: 진짜 호출)
        clock: Callable[[], float] = time.monotonic,  # 지금이 몇 초인지 알려 주는 시계
        sleep: Callable[[float], None] = time.sleep,  # 지정한 초만큼 쉬는 함수
    ) -> None:
        if not oc:
            raise LawApiError("OC가 비어 있습니다")
        # 앞의 밑줄(_oc)은 "이 클래스 안에서만 쓰는 값"이라는 관례다. 밖으로 꺼내 쓰지 않는다.
        # (이 클래스는 __repr__을 따로 만들지 않아서, 객체를 print해도 OC가 찍히지 않는다)
        self._oc = oc
        self.cache_dir = Path(cache_dir)
        self.min_interval = min_interval
        self.timeout = timeout
        self._fetch = fetch or _urlopen_fetch  # fetch를 안 주면 진짜 호출 함수를 쓴다
        self._clock = clock
        self._sleep = sleep
        self._ssl = make_ssl_context()
        # 마지막으로 서버를 부른 시각. 아직 한 번도 안 불렀으면 None(없음)
        self._last_call: float | None = None
        self.calls = 0  # 이번 실행에서 실제로 인터넷을 부른 횟수 (캐시로 넘어간 건 세지 않음)

    # ---- 용도별 호출: 자주 쓰는 요청에 이름을 붙여 둔 것 ------------------------------

    def law_body(self, law_id: str, *, refresh: bool = False) -> dict:
        """현행 법령의 본문(조문 전체)을 가져온다.

        법령 "이름"이 아니라 "법령ID"(예: 011357)로 요청한다.
        이름으로 검색하면 비슷한 이름의 다른 법(시행령 등)이 섞여 나오기 때문이다.
        refresh=True면 저장해 둔 캐시를 무시하고 다시 받는다.
        """
        return self.get(
            "lawService.do",  # 본문을 주는 창구
            {"target": "law", "ID": law_id, "type": "JSON"},
            cache_name=f"law_{law_id}",  # 저장 파일 이름: law_011357.json
            refresh=refresh,
        )

    def law_versions(self, law_id: str, *, refresh: bool = False) -> dict:
        """이 법령의 "버전 목록"(과거·시행예정·현행)을 가져온다. 본문은 받지 않는다.

        왜 필요한가: 개인정보 보호법에는 아직 시행 전인 개정(2027-03-09 시행)이 이미 공포돼 있다.
        버전 목록을 받아 두면 이후 청킹(#5)에서 "현행만 쓸지, 예정까지 쓸지" 정할 근거가 된다.

        nw=1,2,3 → 1:연혁(과거), 2:시행예정, 3:현행 을 모두 달라는 뜻

        알려진 문제 (2026-12-23): 이 요청이 실제 호출에서 30초 시간 초과, 최소 요청(LID만)도
        81초 뒤 HTTP 404였다. 원인 미확인이라 수집 스크립트는 기본으로 호출하지 않는다.
        같은 날 API 전체가 느렸으므로 요청 형식이 아니라 서버 상태 때문이었을 수도 있다.
        LID=법령ID, display=100 → 한 번에 최대 100건
        """
        return self.get(
            "lawSearch.do",  # 목록을 주는 창구
            {"target": "eflaw", "type": "JSON", "nw": "1,2,3", "LID": law_id, "display": "100"},
            cache_name=f"versions_{law_id}",
            refresh=refresh,
        )

    # ---- 공통 처리: 위 두 메서드가 모두 이 함수를 거친다 -------------------------------

    def get(
        self, endpoint: str, params: dict[str, str], *, cache_name: str, refresh: bool = False
    ) -> dict:
        """결과를 돌려준다. 저장해 둔 게 있으면 그걸, 없으면 서버에서 받아 정리한 뒤 돌려준다.

        흐름:
            캐시 있음 ──→ 파일에서 읽어 바로 반환 (인터넷 호출 없음)
            캐시 없음 ──→ 서버 호출 → JSON 확인 → 비밀값 제거 → 검사 → 저장 → 반환

        JSON이 아닌 응답(예: "신청 안 한 API" 안내 웹페이지)은 실패로 보고 저장하지 않는다.
        """
        # 1) 저장 파일 이름이 안전한지 먼저 확인한다
        if not _SAFE_NAME.match(cache_name):
            raise ValueError(f"캐시 이름에 쓸 수 없는 문자가 있습니다: {cache_name!r}")
        cache = self.cache_dir / f"{cache_name}.json"

        # 2) 캐시가 있으면 인터넷을 부르지 않고 파일에서 읽는다
        if cache.exists() and not refresh:
            return json.loads(cache.read_text(encoding="utf-8"))

        # 3) 서버에 요청해서 글자(raw)를 받는다
        raw = self._call(endpoint, params, cache_name)

        # 4) 받은 글자가 JSON인지 확인한다
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            # JSON이 아님 = 오류 안내 페이지일 가능성이 큼.
            # 안내문을 오류 메시지에 담되, 혹시 모를 OC를 먼저 가리고 마지막으로 한 번 더 검사한다.
            text = mask_oc_params(html_to_text(raw))
            assert_no_secret(text, self._oc)
            raise LawApiError(f"[{cache_name}] JSON이 아닌 응답: {text}") from None
        if not isinstance(data, dict):
            raise LawApiError(f"[{cache_name}] 예상과 다른 응답 형식: {type(data).__name__}")

        # 5) 비밀값 제거: 링크 필드를 지우고, 문자열 속 OC=...를 가린다 (redact.py)
        clean = sanitize(data)

        # 6) 저장하기 직전, "실제 OC 값"이 한 글자라도 남았는지 마지막으로 검사한다.
        #    남아 있으면 여기서 오류가 나서 파일이 저장되지 않는다.
        text = json.dumps(clean, ensure_ascii=False, indent=1)
        assert_no_secret(text, self._oc)

        # 7) 폴더가 없으면 만들고 저장한 뒤, 정리된 결과를 돌려준다
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cache.write_text(text, encoding="utf-8")
        return clean

    def _call(self, endpoint: str, params: dict[str, str], name: str) -> str:
        """서버에 요청을 딱 한 번 보낸다. (앞의 밑줄: 이 클래스 안에서만 쓰는 함수)

        하는 일: ① 직전 요청과의 간격이 모자라면 기다린다 ② 요청을 보낸다
                ③ 오류가 나면 주소(OC 포함)를 지운 안전한 오류로 바꿔 던진다.
        """
        # ① 간격 지키기: 마지막 요청 이후 지난 시간이 min_interval보다 짧으면 모자란 만큼 쉰다.
        #    예) 간격 1.1초, 0.2초 지났다면 0.9초를 쉰다. (첫 요청은 기준이 없어서 쉬지 않는다)
        if self._last_call is not None:
            wait = self.min_interval - (self._clock() - self._last_call)
            if wait > 0:
                self._sleep(wait)

        # ② 요청 주소 만들기: 기본주소 + 창구 + ?OC=...&target=...&ID=...
        #    urlencode가 한글·쉼표 같은 특수문자를 주소에 쓸 수 있는 형태로 바꿔 준다.
        url = f"{BASE_URL}{endpoint}?{urllib.parse.urlencode({'OC': self._oc, **params})}"
        try:
            return self._fetch(url, self._ssl, self.timeout)

        # ③ 오류 처리: 원래 오류 객체(HTTPError 등)에는 OC가 든 주소가 들어 있다.
        #    그래서 필요한 정보(상태 코드, 오류 종류)만 꺼내 새 오류를 만들고,
        #    `from None`으로 원래 오류와의 연결을 끊어 화면(traceback)에도 주소가 나오지 않게 한다.
        except urllib.error.HTTPError as e:  # 서버가 오류 코드를 준 경우 (예: 500)
            raise LawApiError(f"[{name}] HTTP 오류 {e.code}") from None
        except urllib.error.URLError as e:  # 서버에 아예 연결하지 못한 경우
            raise LawApiError(f"[{name}] 연결 오류: {type(e.reason).__name__}") from None
        except (TimeoutError, OSError) as e:  # 시간 초과 등 그 밖의 네트워크 문제
            raise LawApiError(f"[{name}] 네트워크 오류: {type(e).__name__}") from None
        finally:
            # finally: 성공이든 실패든 항상 실행된다.
            # 실패해도 서버에 요청은 보낸 것이므로 "마지막 요청 시각"에 포함한다.
            # (실패 직후 곧바로 다시 부르지 않게 하려는 것)
            self._last_call = self._clock()
            self.calls += 1
