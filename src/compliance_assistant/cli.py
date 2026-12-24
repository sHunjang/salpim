"""서버를 운영하는 사람이 쓰는 명령.

첫 관리자 만들기 (한 번만):
    uv run --env-file .env python -m compliance_assistant.cli create-superuser

비밀번호는 화면에 보이지 않게 직접 입력받는다. 명령줄 인자나 환경변수로 받으면 명령 기록이나
파일에 남기 때문이다.
"""

from __future__ import annotations

import argparse
import getpass
import re

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from compliance_assistant.core.config import load_settings
from compliance_assistant.db.models import Base
from compliance_assistant.security.admin import AdminError, create_superuser

MIN_LENGTH, MAX_LENGTH = 12, 128  # 가입할 때와 같은 기준


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="운영 명령")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create-superuser", help="첫 관리자를 만든다 (한 번만)")
    parser.parse_args(argv)

    email = input("관리자 이메일: ").strip()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise SystemExit("이메일 형식이 아닙니다")
    password = getpass.getpass(f"임시 비밀번호 ({MIN_LENGTH}자 이상): ")
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        raise SystemExit(f"비밀번호는 {MIN_LENGTH}~{MAX_LENGTH}자여야 합니다")
    if getpass.getpass("한 번 더: ") != password:
        raise SystemExit("두 비밀번호가 다릅니다")

    engine = create_engine(load_settings().database_url, hide_parameters=True)
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            create_superuser(db, email, password)
    except AdminError as e:
        raise SystemExit(str(e)) from None
    finally:
        engine.dispose()
    print("관리자를 만들었습니다. 첫 로그인 때 비밀번호를 바꿔야 합니다.")


if __name__ == "__main__":
    main()
