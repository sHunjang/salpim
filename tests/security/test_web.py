"""화면 파일을 주는 방식과 보안 헤더를 확인한다."""

import re

import pytest
from fastapi.testclient import TestClient

from compliance_assistant.api.app import WEB


@pytest.fixture
def anonymous(app):
    return TestClient(app)


@pytest.mark.parametrize("path", ["/", "/static/app.js", "/static/style.css", "/static/icon.svg"])
def test_page_files_open_without_login(anonymous, path):
    response = anonymous.get(path)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/", "/static/app.js", "/me"])
def test_every_response_allows_only_our_scripts(anonymous, path):
    policy = anonymous.get(path).headers["content-security-policy"]
    assert "default-src 'none'" in policy and "script-src 'self'" in policy
    assert "unsafe" not in policy


def test_api_answers_are_not_stored(anonymous):
    assert anonymous.get("/records").headers["cache-control"] == "no-store"


def test_files_outside_web_folder_are_not_served(anonymous):
    for path in ("/static/../api/app.py", "/static/%2e%2e/api/app.py"):
        assert anonymous.get(path).status_code == 404


def test_page_never_inserts_html_or_loads_other_sites():
    """답을 HTML로 넣지 않고 글자로만 넣는다는 약속을 코드가 바뀌어도 지킨다."""
    script = (WEB / "app.js").read_text()
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(", script)
    for name in ("app.js", "style.css", "index.html"):
        assert not re.search(
            r"(src|href|url|import|fetch)\W{1,3}https?://", (WEB / name).read_text()
        )
