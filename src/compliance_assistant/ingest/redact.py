"""Open API 응답에서 인증키(OC)가 새지 않게 지우는 함수 모음.

왜 필요한가:
    법제처 Open API 응답의 상세 링크 필드(예: `법령상세링크`, `결정문 상세링크`)에는
    호출할 때 쓴 OC가 그대로 들어 있다. 이 레포는 공개이므로, 응답을 저장·출력·테스트
    픽스처로 쓰기 전에 반드시 지운다 (CLAUDE.md 보안·데이터 규칙).

방어를 세 겹으로 둔다:
    1. redact_links: 링크 필드를 통째로 지운다 (값을 몰라도 동작).
    2. mask_oc_params: 남은 문자열 안의 `OC=값`을 `OC=***`로 가린다 (예상 못 한 필드 대비).
    3. assert_no_secret: 실제 OC 값이 결과에 한 글자라도 남았는지 마지막에 검사한다.
    1·2는 "알려진 모양"을 지우고, 3은 모양과 상관없이 "실제 값"으로 확인한다.
"""

from __future__ import annotations

import re
from typing import Any

# 키 이름이 이렇게 끝나면 링크 필드로 본다. 영문(`...Link`)과 한글(`...링크`) 둘 다 있다.
_LINK_KEY = re.compile(r"(link|링크)$", re.IGNORECASE)

# URL 쿼리의 OC 파라미터. 값은 &, 공백, 따옴표, 꺾쇠 전까지로 본다.
# (?<![A-Za-z]) : "DOC=" 같은 다른 파라미터 이름의 끝부분을 잘못 잡지 않게 한다.
_OC_PARAM = re.compile(r"(?<![A-Za-z])(OC=)[^&\s\"'<>]+", re.IGNORECASE)


def redact_links(obj: Any) -> Any:
    """dict/list를 재귀로 돌며 링크 필드를 제거한 **새 객체**를 돌려준다.

    원본을 바꾸지 않는 이유: 호출한 쪽이 원본을 다른 용도(예: 디버깅)로
    가지고 있을 수 있어, 부수효과 없이 복사본을 만드는 편이 안전하다.
    """
    if isinstance(obj, dict):
        return {
            k: redact_links(v)
            for k, v in obj.items()
            if not (isinstance(k, str) and _LINK_KEY.search(k.strip()))
        }
    if isinstance(obj, list):
        return [redact_links(v) for v in obj]
    return obj


def mask_oc_params(obj: Any) -> Any:
    """모든 문자열 값에서 `OC=값`을 `OC=***`로 바꾼 새 객체를 돌려준다."""
    if isinstance(obj, str):
        return _OC_PARAM.sub(r"\1***", obj)
    if isinstance(obj, dict):
        return {k: mask_oc_params(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [mask_oc_params(v) for v in obj]
    return obj


def sanitize(obj: Any) -> Any:
    """저장·출력 전에 쓰는 한 번에 처리하는 함수: 링크 제거 후 OC 파라미터 가림."""
    return mask_oc_params(redact_links(obj))


def assert_no_secret(text: str, secret: str) -> None:
    """text에 secret이 들어 있으면 예외를 낸다.

    예외 메시지에 secret 자체나 그 주변 문자열을 넣지 않는다
    (메시지가 로그·터미널에 찍히면 그 자체가 유출이 되기 때문).
    """
    if not secret:
        # 빈 값으로 검사하면 항상 "포함"으로 나오므로, 설정 오류로 본다.
        raise ValueError("검사할 비밀값이 비어 있습니다")
    if secret in text:
        raise RuntimeError("출력·저장 대상에 인증키가 남아 있습니다 (값은 표시하지 않음)")
