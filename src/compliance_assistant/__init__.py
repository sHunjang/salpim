"""개인정보·AI 컴플라이언스 어시스턴트 패키지.

버전은 pyproject.toml 한 곳에서만 관리한다. 여기서는 설치된 패키지 메타데이터에서 읽어,
두 곳에 버전을 적어 두다 어긋나는 일을 막는다.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("compliance-assistant")
except PackageNotFoundError:  # 설치하지 않고 소스 폴더만 경로에 올려 실행한 경우
    __version__ = "0.0.0+unknown"
