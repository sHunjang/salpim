"""환경변수에서 서비스 설정을 읽는다. 비밀값은 코드에 두지 않고, 없으면 멈춘다."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    """서비스 설정."""

    # repr=False: 설정을 출력해도 DB 비밀번호가 찍히지 않는다
    database_url: str = field(repr=False)
    # HTTPS에서만 쿠키를 보낸다. 끄는 것은 http로 접속하는 로컬 개발뿐이다
    cookie_secure: bool = True
    # 질의응답 모델을 불러올지. 메모리를 8GB쯤 쓰므로 켜라고 적었을 때만 불러온다
    load_models: bool = False


def load_settings() -> Settings:
    """`uv run --env-file .env ...`로 넘어온 환경변수를 읽는다. .env 파일을 직접 열지 않는다."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL 환경변수가 없습니다. .env.example을 보고 .env에 넣으세요.")
    # "false"라고 정확히 적었을 때만 끈다. 오타가 나면 안전한 쪽(켜짐)으로 간다
    secure = os.environ.get("COOKIE_SECURE", "true").strip().lower() != "false"
    load_models = os.environ.get("LOAD_MODELS", "").strip().lower() == "true"
    return Settings(url, secure, load_models)
