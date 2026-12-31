---
name: open-pr
description: 현재 브랜치로 PR 열기. 변경 파일·검사(ruff, pytest, 비밀·원문 스캔) 확인 후, 승인을 받고 푸시·PR 생성 (템플릿, Closes #N, 이슈 라벨·마일스톤 복사). 이 스킬은 병합하지 않는다. 사용자가 /open-pr을 입력할 때만 실행한다.
# 푸시·PR은 외부에 공개되는 작업이므로 Claude가 스스로 실행하지 못하게 한다.
disable-model-invocation: true
# Context용 읽기 명령만 미리 허용한다. push, pr create는 일부러 넣지 않는다 (매번 승인 받기 위해).
allowed-tools: Bash(git status:*), Bash(git branch --show-current:*), Bash(git log:*), Bash(git diff:*)
---

# PR 열기

## Context (스킬을 열 때 자동 실행된 읽기 명령)
- 현재 브랜치: !`git branch --show-current`
- 작업 폴더 상태: !`git status --short`
- main 이후 커밋: !`git log --oneline origin/main..HEAD`
- main 대비 변경 파일: !`git diff --stat origin/main...HEAD`

## 절차
각 단계 결과를 짧게 보고한다. 문제가 있으면 멈추고 보여준다. 이 스킬 안에서는 `gh pr merge`를 실행하지 않는다. 병합은 CLAUDE.md의 "Git·GitHub 운영" 규칙을 따른다.

1. **전제 확인**
   - 브랜치가 `main`이면 멈춘다.
   - 브랜치 이름 `<type>/<N>-<slug>`에서 이슈 번호 N을 읽는다. 형식이 다르면 멈추고 이슈 번호를 묻는다.
   - 리뷰가 끝나지 않은 파일이 있으면 멈춘다 (CLAUDE.md "코드 리뷰 규칙". 단, "지금 적용되는 진행 방식"이 우선이라 자동 진행 중에는 Claude의 코드 검토와 테스트 통과로 대신한다).
   - 커밋하지 않은 변경이 있으면 멈추고, 커밋할 파일 목록과 커밋 메시지를 제안한다.
     커밋은 승인 후에만, 파일을 하나씩 지정해서 한다 (`git add .` 금지, 커밋 전 `git diff --cached --stat`).

2. **품질 검사** (`pyproject.toml`이 있을 때만. 없으면 "아직 없음(#2 전)"으로 보고)
   - `uv run ruff check .`
   - `uv run ruff format --check .`
   - `uv run pytest -q` (종료 코드 5는 "수집된 테스트 없음"이므로 실패가 아니라 그렇게 보고한다)
   - 실패하면 멈춘다.

3. **공개 레포 안전 검사** (main 대비 변경분 대상). 걸린 값은 **출력에서 가린다** (예: 앞 4자만 보여주고 `***`).
   ```bash
   # 수집 원문 파일이 들어갔는지 (.gitkeep 제외)
   git diff --name-only origin/main...HEAD | grep -E '^data/(raw|processed)/' | grep -v '\.gitkeep$'
   # 추가된 줄에서 OC·*Link·키 형식 찾기
   git diff origin/main...HEAD | grep -nE '^\+.*(OC=[^ &"]+|[A-Za-z]*Link"?[[:space:]]*[:=]|sk-ant-|gh[opsur]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})'
   # .env 자체가 들어갔는지
   git diff --name-only origin/main...HEAD | grep -E '(^|/)\.env$'
   ```
   - 하나라도 걸리면 멈춘다. 오탐이면 사용자가 판단하도록 위치만 보여준다.

4. **PR 본문 작성**: `.github/PULL_REQUEST_TEMPLATE.md`의 양식을 그대로 채운다.
   - "관련 이슈"에 `Closes #N`
   - 확인하지 못한 체크 항목은 지우지 말고 이유를 적는다.
   - 본문 끝에 한 줄: `🤖 Generated with [Claude Code](https://claude.com/claude-code)`
   - 제목: `<type>: <이슈 제목> (#N)`
   - 이슈의 라벨·마일스톤: `gh issue view N --json title,labels,milestone`

5. **승인 받기**: PR 제목, 본문, 라벨, 마일스톤, 실행할 명령을 보여주고 **"푸시하고 PR을 만들까요?"라고 묻고 멈춘다.**

6. **승인 후 실행**
   ```bash
   git push -u origin HEAD
   # 본문은 scratchpad의 임시 파일에 써서 넘긴다 (따옴표·줄바꿈 문제 방지)
   gh pr create --base main --title "<제목>" --body-file <임시 파일> --label "<라벨1>" --label "<라벨2>" --milestone "<마일스톤>"
   ```
   - 만든 PR URL을 보여주고, `gh pr view --json number,state,labels,milestone`으로 라벨·마일스톤이 붙었는지 확인한다.
   - 다음 할 일 안내: "웹에서 Create a merge commit으로 병합한 뒤 /after-merge N"
