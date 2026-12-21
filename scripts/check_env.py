"""개발 환경 점검: Python, 아키텍처, 메모리, MLX 장치를 한 번에 출력한다.

실행:
    uv run python scripts/check_env.py                       # 기본 (dev 그룹)
    uv sync --group train && uv run python scripts/check_env.py   # MLX까지 점검

왜 만들었나:
- 로컬 LLM 크기(tech-decisions 001)를 "느낌"이 아니라 이 맥에서 잰 숫자로 정하기 위해.
  특히 GPU가 쓸 수 있는 권장 메모리(max_recommended_working_set_size)가 모델 크기의 상한이 된다.
- 다른 PC나 CI에서 환경이 다를 때 무엇이 다른지 바로 보이게 하기 위해.

원칙:
- 읽기만 한다. 시스템 설정(예: iogpu.wired_limit_mb)은 바꾸지 않는다 (CLAUDE.md 규칙).
- 표준 라이브러리만 쓰고, MLX는 있으면 점검하고 없으면 "미설치"로 알린다 (train 그룹은 선택).
- 필수 조건(Python 3.12)이 어긋나면 종료 코드 1을 돌려준다. CI에서도 쓸 수 있게 하려는 것.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys

GIB = 1024**3
REQUIRED_PYTHON = (3, 12)


def gib(n: int | None) -> str:
    """바이트를 GiB 문자열로. 값을 모르면 '알 수 없음'."""
    return "알 수 없음" if n is None else f"{n / GIB:.2f} GiB"


def total_memory_bytes() -> int | None:
    """물리 메모리 총량. macOS·Linux 모두 sysconf로 읽을 수 있다 (외부 패키지 불필요)."""
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):  # Windows 등 sysconf가 없는 환경
        return None


def read_sysctl(name: str) -> str | None:
    """macOS sysctl 값을 읽기만 한다. 실패하면 None (다른 OS, 키 없음)."""
    if sys.platform != "darwin":
        return None
    try:
        out = subprocess.run(
            ["sysctl", "-n", name], capture_output=True, text=True, timeout=5, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def check_mlx() -> dict[str, str]:
    """MLX가 설치돼 있으면 장치와 메모리 한도를 읽는다.

    왜 import를 함수 안에서 하나: MLX는 train 그룹(맥 전용)이라 없을 수 있다.
    파일 맨 위에서 import하면 MLX가 없는 환경에서는 스크립트 전체가 실패한다.
    """
    try:
        import mlx.core as mx
    except ImportError:
        return {"상태": "미설치 (uv sync --group train 으로 설치)"}

    result = {"버전": getattr(mx, "__version__", "알 수 없음")}
    result["기본 장치"] = str(mx.default_device())
    result["Metal 사용 가능"] = str(mx.metal.is_available())
    # mlx 0.33에서 확인한 API: mx.device_info(). 예전 위치(mx.metal.device_info)도 대비한다.
    device_info = getattr(mx, "device_info", None) or getattr(mx.metal, "device_info", None)
    if device_info is not None and mx.metal.is_available():
        info = device_info()
        result["GPU 이름"] = str(info.get("device_name", "알 수 없음"))
        result["통합 메모리"] = gib(info.get("memory_size"))
        # GPU에 올릴 수 있는 권장 상한. 모델 가중치 + KV 캐시 + 활성값이 이 안에 들어가야 한다.
        result["GPU 권장 작업 메모리"] = gib(info.get("max_recommended_working_set_size"))
    return result


def main() -> int:
    ok = True
    print("== Python")
    version_ok = sys.version_info[:2] == REQUIRED_PYTHON
    ok &= version_ok
    print(f"  버전: {platform.python_version()}  {'OK' if version_ok else '!! 3.12가 아님'}")
    print(f"  실행 파일: {sys.executable}")
    # 가상환경 안에서 실행 중인지 (sys.prefix가 기본 설치 경로와 다르면 가상환경)
    print(f"  가상환경: {'예' if sys.prefix != sys.base_prefix else '아니오'}")

    print("== 플랫폼")
    print(f"  OS: {platform.system()} {platform.release()}")
    if sys.platform == "darwin":
        print(f"  macOS: {platform.mac_ver()[0]}")
    machine = platform.machine()
    note = "" if machine == "arm64" else "  (MLX·train 그룹은 Apple Silicon 전용)"
    print(f"  아키텍처: {machine}{note}")
    cpu = read_sysctl("machdep.cpu.brand_string")
    if cpu:
        print(f"  CPU: {cpu}")

    print("== 메모리")
    print(f"  물리 메모리: {gib(total_memory_bytes())}")
    wired = read_sysctl("iogpu.wired_limit_mb")
    if wired is not None:
        # 0이면 OS 기본값을 쓰는 상태. 이 값은 읽기만 하고 바꾸지 않는다.
        print(f"  iogpu.wired_limit_mb: {wired} (0 = 기본값, 변경하지 않음)")

    print("== MLX")
    for key, value in check_mlx().items():
        print(f"  {key}: {value}")

    print("\n결과:", "OK" if ok else "필수 조건 불일치")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
