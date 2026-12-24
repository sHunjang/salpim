"""DB가 필요한 테스트를 위해 임시 PostgreSQL을 띄운다.

이미 있는 데이터베이스는 건드리지 않는다. 임시 폴더에 새로 만들고, 끝나면 끈다.
CI처럼 따로 준비된 DB가 있으면 TEST_DATABASE_URL로 알려 준다 (표를 비우므로 시험용만 쓸 것).
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from compliance_assistant.api.app import create_app
from compliance_assistant.core.config import Settings
from compliance_assistant.db.models import Base

_BREW = "/opt/homebrew/opt/postgresql@16/bin"


@pytest.fixture(scope="session")
def database_url():
    if url := os.environ.get("TEST_DATABASE_URL"):
        yield url
        return
    path = f"{os.environ.get('PATH', '')}:{_BREW}"
    initdb, pg_ctl = shutil.which("initdb", path=path), shutil.which("pg_ctl", path=path)
    if not initdb or not pg_ctl:
        pytest.skip("PostgreSQL이 없어 DB 테스트를 건너뜁니다")
    # 소켓 경로는 100자쯤이 한계라 짧은 임시 폴더를 쓴다
    with tempfile.TemporaryDirectory(prefix="pg", dir="/tmp") as folder:
        data = str(Path(folder) / "d")
        subprocess.run(
            [initdb, "-D", data, "-U", "test", "-A", "trust", "-E", "UTF8", "--no-sync"],
            check=True,
            capture_output=True,
        )
        # listen_addresses를 비워 네트워크 포트를 열지 않고 소켓 파일로만 접속한다
        options = f"-c listen_addresses='' -c unix_socket_directories={folder} -c fsync=off"
        log = str(Path(folder) / "log")
        subprocess.run(
            [pg_ctl, "-D", data, "-o", options, "-l", log, "-w", "start"],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        try:
            yield f"postgresql+psycopg://test@/postgres?host={folder}"
        finally:
            subprocess.run([pg_ctl, "-D", data, "-m", "immediate", "stop"], capture_output=True)


@pytest.fixture
def app(database_url):
    """테스트마다 빈 표로 시작하는 앱."""
    app = create_app(Settings(database_url))
    with app.state.engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    yield app
    app.state.engine.dispose()


@pytest.fixture
def new_client(app):
    """브라우저 하나를 흉내 낸다. 여러 번 부르면 서로 쿠키가 다른 브라우저가 된다."""
    return lambda: TestClient(app, base_url="https://testserver")


@pytest.fixture
def client(new_client):
    return new_client()
