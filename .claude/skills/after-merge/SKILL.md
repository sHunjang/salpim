---
name: after-merge
description: PR 병합 후 정리. gh pr view로 MERGED를 확인한 뒤에만 main 최신화·원격 브랜치 정리·로컬 브랜치 삭제(-d). 병합 전이면 중단. 사용자가 /after-merge N을 입력할 때만 실행한다.
argument-hint: <이슈 번호>
# 로컬 브랜치를 지우는 작업이므로 Claude가 스스로 실행하지 못하게 한다.
disable-model-invocation: true
# `Bash(git branch:*)`로 넓히면 `git branch -D`(강제 삭제)까지 확인 없이 허용되므로, 쓰는 명령만 좁게 연다.
allowed-tools: Bash(git status:*), Bash(git branch --show-current:*), Bash(git branch --list:*)
---

# 병합 후 정리: 이슈 #$0

## Context (스킬을 열 때 자동 실행된 읽기 명령)
- 현재 브랜치: !`git branch --show-current`
- 작업 폴더 상태: !`git status --short`
- 로컬 브랜치 목록: !`git branch --list`

## 절차
**MERGED를 확인하기 전에는 아무것도 바꾸지 않는다.** 원격 브랜치 삭제(`git push --delete`)는 하지 않는다.

1. **입력 확인**: `$0`이 숫자가 아니면 "사용법: /after-merge <이슈 번호>"를 보여주고 멈춘다.

2. **대상 브랜치 찾기**: 로컬 브랜치 중 `*/$0-*` 패턴에 맞는 것.
   - 0개이거나 2개 이상이면 멈추고 목록을 보여준다.

3. **병합 확인**: `gh pr view <브랜치> --json number,state,mergedAt,url`
   - `state`가 `MERGED`가 아니면 **즉시 멈춘다.** "아직 병합되지 않았다(state=…)"와 PR URL만 알린다.

4. **커밋하지 않은 변경 확인**: 있으면 멈춘다 (브랜치를 바꾸면 섞이거나 잃을 수 있다).

5. **정리** (MERGED 확인 후에만)
   ```bash
   git switch main
   git pull --ff-only
   git fetch --prune      # 원격에서 지워진 브랜치의 추적 참조만 정리한다
   git branch -d <브랜치>  # -d: 병합된 브랜치만 지운다. -D(강제)는 쓰지 않는다
   ```
   - `git branch -d`가 "not fully merged"로 실패하면 강제로 지우지 말고 멈춰서 보여준다.

6. **결과 확인**
   - `git log --oneline -3`으로 병합 커밋이 main에 들어왔는지 보여준다.
   - 이슈 #$0이 닫혔는지: `gh issue view $0 --json state`
   - 보드 상태가 Done인지 (이슈가 닫히면 내장 워크플로가 바꾼다):
     `gh project item-list <번호> --owner <소유자> --limit 1000 --format json --jq ".items[] | select(.content.number==$0) | .status"`
     (프로젝트 번호는 "Compliance Assistant" 제목의 열린 프로젝트로 찾는다)

7. CLAUDE.md "단계(이슈)가 끝날 때마다" 절차 중 남은 것(현재 상태 갱신, `docs/progress.md`에 한 줄, 다음 단계 한 줄)을 안내한다. 면접 질문은 "지금 적용되는 진행 방식"에 따라 프로젝트가 끝난 뒤에 낸다.
