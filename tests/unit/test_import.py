"""패키지가 src 레이아웃으로 제대로 설치됐는지 확인하는 가장 작은 테스트.

왜 필요한가: src 레이아웃은 "설치된 패키지"만 import되게 해서, 레포 루트의 파일을
실수로 import하는 문제를 막는다. 그 전제가 깨지면(설치 누락, 경로 설정 오류) 이후의
모든 테스트가 엉뚱한 코드를 시험하게 되므로 맨 먼저 확인한다.
"""

from importlib.metadata import version
from pathlib import Path

import compliance_assistant


def test_package_imports_from_src() -> None:
    # import된 파일이 레포의 src/ 아래에 있어야 한다 (다른 곳의 같은 이름 패키지가 아님)
    package_dir = Path(compliance_assistant.__file__).resolve().parent
    assert package_dir.parent.name == "src"


def test_version_matches_metadata() -> None:
    # __version__이 pyproject.toml(설치 메타데이터)과 같아야 한다
    assert compliance_assistant.__version__ == version("compliance-assistant")
