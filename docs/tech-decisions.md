# 기술 결정 기록

면접에서 "왜 그렇게 했나"에 답하기 위한 기록이다. 각 결정은 **선택 / 대안 / 이유**로 쓴다.
확인하지 못한 사실은 "미확인"으로 표시한다.

## 번호 붙은 결정 (ADR)

큰 기술 선택은 번호를 붙여 따로 쓴다.

| 번호 | 제목 | 상태 |
|---|---|---|
| 001 | 로컬 LLM 크기 (3~4B 4bit 기본, 7~8B 비교용) | 예정 (#2) |
| 002 | 패키지·환경 관리 uv | 예정 (#2) |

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
