"""FastAPI 앱을 만든다.

실행: uv run --env-file .env uvicorn --factory compliance_assistant.api.app:create_app
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from compliance_assistant.api.qa_worker import QaWorker
from compliance_assistant.api.routes import admin, auth, checks, qa, records
from compliance_assistant.core.config import Settings, load_settings
from compliance_assistant.db.models import Base
from compliance_assistant.routing.assistant import load_assistant
from compliance_assistant.security.pii import install_log_masking

WEB = Path(__file__).parent.parent / "web"
# 브라우저에게 "이 서버의 파일만 쓰라"고 알린다. 답에 스크립트가 섞여도 실행되지 않는다
MAX_BODY = 1_000_000  # 글자 10만 자(UTF-8로 30만 바이트쯤)를 넉넉히 담는 크기
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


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
    app.state.qa = QaWorker(load_assistant) if settings.load_models else None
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
        # 큰 요청은 읽기 전에 거절한다. 길이를 알리지 않는 방식(chunked)은 받지 않는다
        length = request.headers.get("content-length", "0")
        if "transfer-encoding" in request.headers or not length.isdigit():
            return JSONResponse({"detail": "요청의 길이를 알 수 없습니다"}, status_code=411)
        if int(length) > MAX_BODY:
            return JSONResponse({"detail": "내용이 너무 큽니다"}, status_code=413)
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        # 질문과 답이 브라우저 저장 공간에 남지 않게 한다. 화면 파일은 바뀌었는지 매번 확인한다
        is_page = request.url.path == "/" or request.url.path.startswith("/static/")
        response.headers["Cache-Control"] = "no-cache" if is_page else "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def hide_input(_request: Request, exc: RequestValidationError) -> JSONResponse:
        """기본 오류 응답은 보낸 값(비밀번호 포함)을 되돌려 준다. 위치와 이유만 남긴다."""
        detail = [{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]
        return JSONResponse({"detail": detail}, status_code=422)

    for module in (auth, records, qa, checks, admin):
        app.include_router(module.router)

    # 화면 파일에는 비밀이 없어 로그인 없이 준다. 자료는 모두 위의 API가 로그인을 확인하고 준다
    app.mount("/static", StaticFiles(directory=WEB), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(WEB / "index.html")

    return app
