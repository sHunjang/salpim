---
name: start-issue
description: 이슈 작업 시작. main 최신화, type/N-slug 브랜치 생성, 프로젝트 보드 In Progress, 수락 기준 요약. 사용자가 /start-issue N을 입력할 때만 실행한다.
argument-hint: <이슈 번호>
# git·GitHub 상태를 바꾸므로 Claude가 스스로 실행하지 못하게 한다 (사용자 입력으로만 실행).
disable-model-invocation: true
# 아래 Context의 !`...`는 스킬이 열리는 순간 확인 없이 실행된다. 그래서 읽기 명령만 허용한다.
allowed-tools: Bash(git status:*), Bash(git branch --show-current:*), Bash(git log:*)
---

# 이슈 시작: #$0

## Context (스킬을 열 때 자동 실행된 읽기 명령)
- 현재 브랜치: !`git branch --show-current`
- 작업 폴더 상태: !`git status --short`
- 최근 커밋: !`git log --oneline -3`

## 절차
각 단계의 결과를 짧게 보고한다. 실패하면 거기서 멈추고 원인을 설명한다. 삭제 명령은 쓰지 않는다.

1. **입력 확인**: `$0`이 숫자가 아니면 "사용법: /start-issue <이슈 번호>"를 보여주고 멈춘다.

2. **이슈 읽기**: `gh issue view $0 --json number,title,state,labels,milestone,body`
   - 닫힌 이슈면 멈춘다.
   - 라벨 중 `type:*`가 없으면 멈추고 어떤 type인지 묻는다.

3. **작업 폴더 확인**: 위 Context의 작업 폴더 상태에 커밋하지 않은 변경이 있으면 멈춘다.
   변경을 버리거나 stash하지 않는다 (사용자의 작업일 수 있다). 무엇이 남아 있는지만 보여준다.

4. **main 최신화**: `git switch main && git pull --ff-only`
   - fast-forward가 안 되면 멈춘다 (로컬 main이 원격과 갈라진 상태라 사람이 판단해야 한다).

5. **브랜치 생성**: 이름은 `<type>/<N>-<slug>`
   - `<type>`: `type:*` 라벨의 뒷부분 (예: `type:feat` → `feat`)
   - `<slug>`: 이슈 제목을 영어 2~4단어 kebab-case로 줄인다 (예: "조문 단위 청킹" → `article-chunking`)
   - 같은 이름의 브랜치가 이미 있으면 새로 만들지 말고 그 브랜치로 전환할지 묻는다.
   - `git switch -c <브랜치>`

6. **보드 상태를 In Progress로**: 프로젝트 번호는 고정하지 않고 제목으로 찾는다.
   ```bash
   O=$(gh repo view --json owner --jq .owner.login)
   P=$(gh project list --owner "$O" --format json --jq '.projects[] | select(.title=="Compliance Assistant" and (.closed|not)) | .number')
   PID=$(gh project view "$P" --owner "$O" --format json --jq .id)
   FID=$(gh project field-list "$P" --owner "$O" --format json --jq '.fields[] | select(.name=="Status") | .id')
   OPT=$(gh project field-list "$P" --owner "$O" --format json --jq '.fields[] | select(.name=="Status") | .options[] | select(.name=="In Progress") | .id')
   IID=$(gh project item-list "$P" --owner "$O" --limit 1000 --format json --jq ".items[] | select(.content.number==$0) | .id")
   gh project item-edit --id "$IID" --project-id "$PID" --field-id "$FID" --single-select-option-id "$OPT"
   ```
   - 열린 프로젝트가 정확히 1개가 아니거나, 이슈가 보드에 없으면 상태 변경을 건너뛰고 그 사실을 알린다 (작업 시작 자체는 막지 않는다).
   - 변경 후 `gh project item-list`로 다시 읽어 In Progress인지 확인한다.

7. **수락 기준 요약**: 이슈 본문의 "수락 기준" 체크리스트를 번호 목록으로 요약하고,
   CLAUDE.md의 "지금 적용되는 진행 방식"을 먼저 따르고, 그 절이 없으면 "코드 리뷰 규칙"에 맞춰 리뷰 묶음(한 번에 파일 3개 이하)으로 나눈 작업 순서를 제안한다.

8. **`hand-written` 라벨이 있으면 힌트 모드**: 정답 코드를 먼저 주지 않는다.
   함수 시그니처, 뼈대, 힌트, 테스트 케이스부터 주고, 사용자가 쓴 코드를 리뷰한다.
   사용자가 막혀서 정답을 달라고 할 때만 정답과 이유를 준다.

9. 여기서 멈추고 사용자가 작업 순서를 확인할 때까지 기다린다.
