# 기술 결정 기록

면접에서 "왜 그렇게 했나"에 답하기 위한 기록이다. 각 결정은 **선택 / 대안 / 이유**로 쓴다.
확인하지 못한 사실은 "미확인"으로 표시한다.

## 번호 붙은 결정 (ADR)

큰 기술 선택은 번호를 붙여 따로 쓴다.

| 번호 | 제목 | 상태 |
|---|---|---|
| 001 | 로컬 LLM 크기 (3~4B 4bit 기본, 7~8B 비교용) | 결정 (2026-12-21) |
| 002 | 패키지·환경 관리 uv | 결정 (2026-12-21) |

### 001 · 로컬 LLM 크기: 3~4B 4bit 기본, 7~8B는 비교용

**측정값** (`scripts/check_env.py`, 2026-12-21, MacBook M3 Pro)
- 통합 메모리 18.00 GiB, MLX가 알려 준 **GPU 권장 작업 메모리 13.32 GiB** (`max_recommended_working_set_size`)
- `iogpu.wired_limit_mb = 0` (OS 기본값, 바꾸지 않는다)

**판단 근거** (아래 크기는 "파라미터 수 × 비트" 계산에 따른 **추정**이다. 실제 사용량은 5주차에 모델별로 잰다)
- 4bit 가중치는 대략 파라미터당 0.5바이트에 양자화 부가 정보가 더해진다. 4B는 약 2GB대, 8B는 약 4GB대로 추정한다.
- 13.32 GiB 안에는 가중치 말고도 들어갈 것이 많다.
  - KV 캐시: RAG는 검색한 조문을 길게 넣으므로 문맥이 길어지고, 그만큼 커진다.
  - 임베딩·리랭커 모델
  - LoRA 학습 때의 활성값·그래디언트·옵티마이저 상태
- 같은 통합 메모리를 OS, VS Code, 브라우저와 나눠 쓴다.
- 그래서 학습(5주차)까지 여유가 남는 **3~4B 4bit를 기본**으로 하고, **7~8B는 추론 품질 비교용**으로만 쓴다.

**대안**
- 7~8B를 기본으로: 품질은 나을 수 있지만, 긴 문맥 + 학습에서 메모리가 빠듯하다.
- 1B 이하: 메모리는 넉넉하지만 한국어 법령 문장 이해가 부족할 가능성이 크다 (미확인).

**미확인 (정하지 않음)**: 구체적인 모델 이름, 한국어 성능, 라이선스, 모델별 실제 메모리. 후보 2~3개는 공식 모델 카드로 확인한 뒤 정한다.

#### 후보 조사 (2026-12-21)

표기 원칙: 레포·문서에 회사 이름을 쓰지 않는다는 규칙에 따라 **모델 ID만** 적고 개발사 이름은 쓰지 않는다 (사용자 결정, 2026-12-21).
라이선스·파라미터 수·MLX 4bit 파일 크기는 Hugging Face 모델 API와 LICENSE 파일로 확인한 값이다.
**한국어 성능은 미확인**: 3~4B급 한국어 벤치마크를 신뢰할 만한 출처에서 찾지 못했다. 우리 평가셋으로 직접 잰다.

**1차 후보 (3~4B)**

| 모델 ID | 라이선스 | 파라미터 | MLX 4bit 가중치 | 메모 |
|---|---|---|---|---|
| `Qwen/Qwen3.5-4B` | Apache 2.0 | 4.66B | 2.83 GiB (`mlx-community/Qwen3.5-4B-MLX-4bit`) | 모델 카드에 "201개 언어·방언 지원". 한국어 수치는 없음 |
| `kakaocorp/kanana-2-3b-instruct` | 자체 오픈 라이선스 | 3.51B | 1.85 GiB (`mlx-community/kanana-2-3b-instruct-4bit`) | 한국어 특화. 제3자에게 API·클라우드 등으로 제공하려면 별도 상업 라이선스 필요 (LICENSE 4.1) |
| `google/gemma-4-E4B-it` | Apache 2.0 | 8.00B (실효 4B) | 4.79 GiB (`mlx-community/gemma-4-e4b-it-4bit`) | 이름은 4B지만 메모리는 7B급에 가깝다 |

- 대안: `Qwen/Qwen3-4B-Instruct-2507` (Apache 2.0, 4.02B, 2.11 GiB). 한 세대 이전이지만 더 가볍다.

**비교용 (7~9B)**

| 모델 ID | 라이선스 | 파라미터 | MLX 4bit 가중치 |
|---|---|---|---|
| `Qwen/Qwen3.5-9B` | Apache 2.0 | 9.65B | 5.54 GiB |
| `LGAI-EXAONE/EXAONE-3.5-7.8B-Instruct` | 비상업·연구 전용 (NC) | 7.82B | 4.10 GiB |

**제외**

| 모델 ID | 이유 |
|---|---|
| `LGAI-EXAONE/EXAONE-3.5-2.4B-Instruct`, `LGAI-EXAONE/EXAONE-4.0-1.2B` | 연구 목적 전용(NC). 평가 비교에는 쓸 수 있으나 LoRA 결과 배포·클라우드 데모에 제약. 한국어 참고 비교 후보로만 남김 |
| `CohereLabs/tiny-aya-global` | CC BY-NC 4.0 (비상업) |
| `meta-llama/Llama-3.2-3B-Instruct` | 모델 카드의 언어 목록에 한국어 없음, 승인 필요 |
| `microsoft/Phi-4-mini-instruct` | MIT지만 모델 카드의 언어 목록에 한국어 없음 |
| `google/gemma-3-4b-it` | 이전 세대, 별도 약관·승인 필요 |
| `naver-hyperclovax/HyperCLOVAX-SEED-Text-Instruct-1.5B` | 3B 이상 텍스트 모델 없음, 자체 라이선스 |

**추천 (잠정)**: 1차 후보 3개 + 비교용 `Qwen/Qwen3.5-9B`. Apache 2.0 모델이 둘이라 배포·데모에 제약이 없고, 한국어 특화 모델을 대조군으로 둔다.
**최종 선정**: 2주차에 평가셋 점수와 메모리 실측으로 정한다.

**선정 전에 확인할 것**
1. 후보별 한국어 법령 질의 품질 (평가셋)
2. 설치된 mlx-lm(0.32.2)이 각 모델 구조를 불러오는지 (실제 로드)
3. llama.cpp(GGUF) 변환 지원 여부 (6주차 배포 경로)
4. 무료 공개 클라우드 데모가 `kanana-2-3b-instruct` 라이선스 4.1의 "제3자 제공"에 해당하는지. 해당하면 데모용은 Apache 2.0 모델로 한다

### 002 · 패키지·환경 관리: uv

- **선택**: uv 0.13.15. Python 3.12도 uv가 설치·관리한다. 빌드 백엔드는 `uv_build`, 의존성 그룹은 `dev`(pytest, ruff)와 `train`(mlx-lm).
- **대안**: pip + venv (잠금 파일이 없어 재현성이 약함), Poetry (그룹·잠금은 있으나 Python 버전 관리는 별도 도구 필요), conda (과학 패키지엔 강하지만 무겁고, 이 프로젝트에는 필요 없음).
- **이유**
  - 도구 하나로 Python 설치, 가상환경, 의존성 잠금(`uv.lock`), 실행(`uv run`)을 모두 한다.
  - 의존성 그룹은 표준(PEP 735) `[dependency-groups]` 형식이다.
  - 스크립트 인라인 의존성(PEP 723)도 지원해서 `gh_bootstrap.py`를 가상환경 없이 돌릴 수 있었다.
  - 설치가 빠르다.
- **버전 전략**: `pyproject.toml`에는 하한(`>=`)만 적고, 정확한 버전은 커밋된 `uv.lock`이 고정한다 (애플리케이션이라 재현성이 우선).
- **주의**
  - `uv.lock`은 uv 전용 형식이다.
  - 그냥 `uv sync`를 하면 지정하지 않은 그룹(`train`)의 패키지를 **지운다**. `train`이 필요하면 `uv sync --group train`으로 설치한다. `uv run`은 지우지 않는다.

## 개발 도구·운영 결정

### 2026-12-17 · Claude Code 플러그인 3개 설치 (project 범위)
공식 마켓플레이스 `claude-plugins-official`(Anthropic 제작)에서 골랐다. project 범위로 설치해 `.claude/settings.json`에 기록되므로 다른 PC에서도 같은 구성이 재현된다.
- **security-guidance**: 공개 레포라 키가 섞이는 사고를 한 겹 더 막기 위해. 편집 시 위험 패턴 경고, 커밋 시 키 검사와 LLM 검토. 대가는 턴·커밋마다 추가 LLM 호출(비용·시간).
- **pyright-lsp**: Python 타입 검사. pyright 본체가 필요해서 #2에서 설치하고 동작을 확인한다 (현재 미동작).
- **claude-md-management**: CLAUDE.md가 길고 "현재 상태"를 매 단계 갱신하므로, 코드와 어긋나는지 점검하는 용도.
- 설치하지 않은 것: `code-review`·`pr-review-toolkit`(내장 `/code-review`와 겹침), `frontend-design`(4주차 UI 작업 때 검토).

### 2026-12-18 · 작업 계획의 단일 출처 `docs/plan/issues.yaml` + 부트스트랩 스크립트
- 선택: yaml에 라벨·마일스톤·이슈를 적고, `scripts/gh_bootstrap.py`가 `gh` CLI로 GitHub에 반영(멱등, `--dry-run`, 삭제 기능 없음).
- 대안: GitHub 웹에서 직접 생성(재현 불가), JSON 계획 파일(사람이 읽기 불편).
- 이유: 계획을 코드처럼 리뷰·버전 관리하고, 같은 결과를 언제든 다시 만들 수 있게.
- 스크립트 의존성(pyyaml)은 PEP 723 인라인 메타데이터로 적고 `uv run`으로 실행한다. 프로젝트 가상환경(#2) 없이도 돌고, 그 환경을 더럽히지 않는다.

### 2026-12-18 · 마일스톤 마감일을 쓰지 않음
- 선택: 마일스톤은 주차 이름만 두고 마감일은 비운다. 일정의 기준은 CLAUDE.md "일정".
- 대안: 마감일 시각을 조정해 다시 설정.
- 이유: API로 넣은 날짜가 하루 앞당겨 저장되는 문제가 있었고(trouble-shooting 참고), 1인 프로젝트라 보드의 마감일이 주는 이득이 작다.

### 2026-12-21 · `.env` 차단 규칙: `Read(.env)` + `Edit(.env)`, settings.json과 settings.local.json 양쪽
- 선택: 두 규칙만 둔다. 커밋되는 `.claude/settings.json`에도 넣는다.
- 대안: `Write(.env)` 규칙 추가 → 공식 문서상 **문법은 받아들여지지만 매칭되지 않는다**. Write는 `Edit` 규칙이 함께 막는다.
- 이유: 앞에 아무것도 붙이지 않은 `.env`는 gitignore처럼 해석되어 하위 폴더의 `.env`도 막는다. settings.json에 넣으면 다른 PC에서 클론해도 처음부터 적용된다.
- 한계: Claude Code의 도구 단위 차단일 뿐, 파일을 직접 여는 스크립트는 막지 못할 수 있다 (문서 경고, 직접 시험은 못 함).

### 2026-12-21 · 이슈 템플릿은 YAML 양식(issue forms)
- 선택: `.github/ISSUE_TEMPLATE/task.yml`, `bug.yml`.
- 대안: 마크다운 템플릿 (더 단순하지만 필수 칸을 강제할 수 없음).
- 이유: 요약·수락 기준 같은 칸을 필수로 만들 수 있다. 단, 필수 칸 강제는 공개 레포에서만 동작한다.

### 2026-12-21 · 작업 흐름 커맨드를 스킬 형식으로 (`.claude/skills/`)
- 선택: `start-issue`, `open-pr`, `after-merge`를 `.claude/skills/<이름>/SKILL.md`로. 모두 `disable-model-invocation: true`.
- 대안: `.claude/commands/*.md` (여전히 동작하지만, 공식 문서는 새 작업에 스킬을 권장).
- 이유: 스킬은 보조 파일을 둘 수 있다. git·GitHub 상태를 바꾸는 작업이라 사용자가 입력할 때만 실행되게 했고, 확인 없이 실행되는 `allowed-tools`에는 읽기 명령만 넣었다.

### 2026-12-21 · MLX(`train` 그룹)는 필요할 때만 설치
- 선택: `uv sync --group train`으로 필요할 때만 설치한다. 기본 그룹은 `dev`만.
- 대안: `[tool.uv] default-groups = ["dev", "train"]`로 맥에서 항상 설치.
- 이유: 1~4주차에는 MLX를 쓰지 않는다. `train`은 의존 패키지 38개(Metal 라이브러리 약 79MiB 포함)라 기본 설치를 가볍게 둔다. Linux(CI·Docker)에서는 플랫폼 조건(`sys_platform == 'darwin' and platform_machine == 'arm64'`)으로 어차피 건너뛴다.

### 2026-12-21 · pyright 본체는 Homebrew로 설치
- 선택: `brew install pyright` (1.1.414, MIT). 프로젝트 쪽 설정은 `pyproject.toml`의 `[tool.pyright]`(`venvPath`, `venv=".venv"`).
- 대안: `dev` 그룹에 넣기(`.venv/bin`은 가상환경을 켜야 PATH에 잡힘), `uv tool install`(설치 위치 `~/.local/bin`이 이 맥의 PATH에 없음).
- 이유: pyright-lsp 플러그인은 `pyright-langserver`를 **PATH에서** 찾는다. Homebrew의 `/opt/homebrew/bin`은 PATH에 있다. 확인 결과 셸에 다른 가상환경이 켜져 있어도 프로젝트 `.venv`를 기준으로 검사한다.
- 한계: 시스템 전역 설치라 다른 PC에서는 따로 설치해야 한다. CI에서 타입 검사를 하게 되면 그때 `dev` 그룹 추가를 다시 검토한다.
