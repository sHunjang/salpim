"""FastAPI 앱을 만든다.

실행: uv run --env-file .env uvicorn --factory compliance_assistant.api.app:create_app
"""

from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from compliance_assistant.api.qa_worker import QaWorker
from compliance_assistant.api.routes import admin, auth, qa, records
from compliance_assistant.core.config import Settings, load_settings
from compliance_assistant.db.models import Base
from compliance_assistant.rag.qa import load_service
from compliance_assistant.security.pii import install_log_masking


def create_app(settings: Settings | None = None) -> FastAPI:
    install_log_masking()  # 무엇보다 먼저: 뒤에서 나는 오류의 로그도 가린다
    settings = settings or load_settings()
    # hide_parameters: DB 오류 메시지에 이메일이나 해시가 찍히지 않게 한다
    engine = create_engine(settings.database_url, pool_pre_ping=True, hide_parameters=True)
    # 없는 표만 만든다. 표 모양이 바뀌기 시작하면 Alembic(변경 이력 관리)으로 바꾼다
    Base.metadata.create_all(engine)

    # 자동 API 문서는 끈다. 로그인 없이 관리자 기능의 목록이 보이기 때문이다
    app = FastAPI(title="Compliance Assistant", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.qa = QaWorker(load_service) if settings.load_models else None
    app.state.engine = engine
    app.state.sessionmaker = sessionmaker(engine, expire_on_commit=False)

    @app.middleware("http")
    async def same_origin_only(request: Request, call_next):
        """다른 사이트가 보낸 변경 요청을 막는다. SameSite 쿠키에 더한 두 번째 겹이다."""
        origin = request.headers.get("origin")
        if (
            origin
            and request.method not in ("GET", "HEAD", "OPTIONS")
            and urlsplit(origin).netloc != request.headers.get("host")
        ):
            return JSONResponse({"detail": "허용되지 않은 출처입니다"}, status_code=403)
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def hide_input(_request: Request, exc: RequestValidationError) -> JSONResponse:
        """기본 오류 응답은 보낸 값(비밀번호 포함)을 되돌려 준다. 위치와 이유만 남긴다."""
        detail = [{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]
        return JSONResponse({"detail": detail}, status_code=422)

    for module in (auth, records, qa, admin):
        app.include_router(module.router)
    return app
