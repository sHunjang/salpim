# /// script
# requires-python = ">=3.12"
# dependencies = ["pyyaml"]
# ///
"""docs/plan/issues.yaml을 읽어 GitHub에 라벨·마일스톤·프로젝트·이슈를 만든다.

실행:
    uv run scripts/gh_bootstrap.py --dry-run   # 무엇을 만들지 보여주기만 한다
    uv run scripts/gh_bootstrap.py             # 실제로 만든다

왜 이렇게 만들었나:
- 맨 위 `# /// script` 블록(PEP 723)에 의존성을 적어 두면 `uv run`이 임시 환경을 만들어
  실행한다. 프로젝트 가상환경(이슈 #2)이 생기기 전에도 돌릴 수 있고, 그 환경을 더럽히지 않는다.
- GitHub 호출은 전부 `gh` CLI로 한다. 토큰을 코드에서 직접 다루지 않기 위해서다.
- 멱등(idempotent): 여러 번 실행해도 결과가 같다. 이미 있는 것은 이름·제목으로 찾아서 건너뛴다.
- 삭제 기능은 일부러 없다. yaml에서 지운 항목도 GitHub에서는 지우지 않는다.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import yaml

# 대상 레포 이름은 이 한 곳에서만 정의한다 (CLAUDE.md 규칙). --repo로 바꿀 수 있다.
DEFAULT_REPO = "sHunjang/salpim"

# 이 파일 위치 기준으로 계획 파일을 찾는다. 어느 폴더에서 실행해도 같은 파일을 읽게 하려는 것.
PLAN_PATH = Path(__file__).resolve().parent.parent / "docs" / "plan" / "issues.yaml"

# 목록 조회 상한. gh 기본값(30)으로는 이슈가 늘면 일부를 못 보고 "없다"고 착각해 중복 생성한다.
LIST_LIMIT = 1000


# ─────────────────────────────────────────────
# gh 호출 도우미
# ─────────────────────────────────────────────
def gh(*args: str) -> str:
    """gh 명령을 실행하고 표준출력을 돌려준다. 실패하면 오류를 보여주고 바로 멈춘다.

    왜: 인자를 리스트로 넘겨(shell=False) 제목에 따옴표·공백이 있어도 셸이 해석하지 않게 한다.
    중간에 실패했을 때 계속 진행하면 반쯤 만들어진 상태가 되므로 즉시 종료한다.
    다시 실행하면 멱등성 덕분에 이미 만든 것은 건너뛰고 이어서 진행된다.
    """
    result = subprocess.run(["gh", *args], capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[오류] gh {' '.join(args[:3])} ...\n{result.stderr.strip()}", file=sys.stderr)
        sys.exit(1)
    return result.stdout


def gh_json(*args: str):
    """gh 명령의 JSON 출력을 파이썬 객체로 바꿔 돌려준다."""
    return json.loads(gh(*args) or "null")


# ─────────────────────────────────────────────
# 계획 파일 읽기와 검증
# ─────────────────────────────────────────────
def load_plan(path: Path) -> dict:
    """yaml을 읽고, GitHub에 쓰기 전에 내부 참조가 맞는지 먼저 확인한다.

    왜: 이슈가 없는 라벨·마일스톤을 가리키면 gh가 중간에 실패한다.
    그러면 이슈 일부만 만들어진 상태가 되므로, 아무것도 만들기 전에 잡아낸다.
    """
    # safe_load: yaml 안의 임의 파이썬 객체 생성을 막는다 (yaml.load는 위험).
    plan = yaml.safe_load(path.read_text(encoding="utf-8"))

    label_names = {label["name"] for label in plan["labels"]}
    milestone_titles = {m["title"] for m in plan["milestones"]}
    errors = []
    for m in plan["milestones"]:
        try:
            # 날짜는 문자열로 비교하지 않고 파싱해서 검증한다 (CLAUDE.md 규칙).
            date.fromisoformat(m["due_on"])
        except (ValueError, TypeError):
            errors.append(f"마일스톤 날짜 형식 오류: {m['title']} → {m['due_on']!r}")
    titles_seen = set()
    for issue in plan["issues"]:
        if issue["title"] in titles_seen:
            # 제목으로 기존 이슈를 찾기 때문에 제목이 겹치면 두 번째 이슈가 영영 안 만들어진다.
            errors.append(f"이슈 제목 중복: {issue['title']}")
        titles_seen.add(issue["title"])
        for label in issue["labels"]:
            if label not in label_names:
                errors.append(f"정의되지 않은 라벨: {issue['title']} → {label}")
        if issue["milestone"] not in milestone_titles:
            errors.append(f"정의되지 않은 마일스톤: {issue['title']} → {issue['milestone']}")
    if errors:
        print("[계획 파일 오류]\n  " + "\n  ".join(errors), file=sys.stderr)
        sys.exit(1)
    return plan


def issue_body(issue: dict) -> str:
    """yaml의 summary와 acceptance를 이슈 본문 마크다운으로 조립한다.

    왜: 모든 이슈가 같은 양식(요약 + 수락 기준 체크리스트)을 갖게 해서,
    PR을 낼 때 체크리스트를 하나씩 지워 가며 확인할 수 있게 한다.
    """
    lines = [issue["summary"].strip(), "", "## 수락 기준"]
    lines += [f"- [ ] {item}" for item in issue["acceptance"]]
    footer = "_이 이슈는 `docs/plan/issues.yaml`에서 `scripts/gh_bootstrap.py`로 생성했다._"
    lines += ["", "---", footer]
    return "\n".join(lines)


# ─────────────────────────────────────────────
# 단계별 동기화: 없으면 만들고, 있으면 건너뛴다
# ─────────────────────────────────────────────
def sync_labels(repo: str, labels: list[dict], dry_run: bool) -> None:
    """우리 라벨만 추가한다. GitHub 기본 라벨(bug, enhancement 등)은 건드리지 않는다."""
    existing = {
        x["name"]
        for x in gh_json("label", "list", "-R", repo, "--limit", str(LIST_LIMIT), "--json", "name")
    }
    for label in labels:
        if label["name"] in existing:
            print(f"  = 라벨 있음: {label['name']}")
            continue
        print(f"  + 라벨 생성: {label['name']}")
        if not dry_run:
            # --force를 쓰지 않는다: 이미 있는 라벨의 색·설명을 덮어쓰지 않기 위해서.
            gh(
                "label",
                "create",
                label["name"],
                "-R",
                repo,
                "--color",
                label["color"],
                "--description",
                label["description"],
            )


def sync_milestones(repo: str, milestones: list[dict], dry_run: bool) -> None:
    """마일스톤을 만든다. gh에는 milestone 명령이 없어서 REST API(gh api)를 쓴다."""
    # state=all: 닫힌 마일스톤도 "있음"으로 봐야 같은 이름을 다시 만들지 않는다.
    # --paginate: 100개가 넘어도 전부 가져온다.
    existing = {
        m["title"]
        for m in gh_json("api", "--paginate", f"repos/{repo}/milestones?state=all&per_page=100")
    }
    for m in milestones:
        if m["title"] in existing:
            print(f"  = 마일스톤 있음: {m['title']}")
            continue
        # GitHub API는 마감일을 ISO 8601 시각으로 받는다. 날짜만 있으므로 UTC 자정으로 보낸다.
        # (주의) UI에 표시되는 날짜가 하루 어긋나는지는 실제 생성 후 확인이 필요하다.
        due_on = f"{date.fromisoformat(m['due_on']).isoformat()}T00:00:00Z"
        print(f"  + 마일스톤 생성: {m['title']} (마감 {m['due_on']})")
        if not dry_run:
            gh(
                "api",
                "--method",
                "POST",
                f"repos/{repo}/milestones",
                "-f",
                f"title={m['title']}",
                "-f",
                f"due_on={due_on}",
            )


def sync_project(repo: str, spec: dict, dry_run: bool) -> int | None:
    """프로젝트를 찾거나 만들고, 비공개로 맞추고, 레포에 연결한다. 프로젝트 번호를 돌려준다.

    왜 열린 프로젝트만 재사용하나: 예전에 닫아 둔 같은 이름의 프로젝트에는 지난 시도의
    항목이 남아 있을 수 있다. 몰래 다시 여는 대신 경고만 하고 새로 만든다.
    dry-run에서 아직 없는 프로젝트는 번호를 모르므로 None을 돌려준다.
    """
    owner = repo.split("/")[0]
    projects = gh_json(
        "project",
        "list",
        "--owner",
        owner,
        "--closed",
        "--limit",
        str(LIST_LIMIT),
        "--format",
        "json",
    )["projects"]
    same_title = [p for p in projects if p["title"] == spec["title"]]
    open_match = next((p for p in same_title if not p["closed"]), None)
    for p in same_title:
        if p["closed"]:
            print(f"  ! 같은 이름의 닫힌 프로젝트가 있음 (재사용 안 함): {p['url']}")

    if open_match:
        number, public = open_match["number"], open_match["public"]
        print(f"  = 프로젝트 있음: {spec['title']} (#{number})")
    else:
        print(f"  + 프로젝트 생성: {spec['title']}")
        if dry_run:
            print(f"  + 공개 범위 설정: {spec['visibility']}")
            print(f"  + 레포 연결: {repo}")
            return None
        created = gh_json(
            "project", "create", "--owner", owner, "--title", spec["title"], "--format", "json"
        )
        number, public = created["number"], created.get("public")

    # gh project create에는 공개 범위 옵션이 없어서, 만든 뒤 edit로 맞춘다.
    want_public = spec["visibility"].lower() == "public"
    if public != want_public:
        print(f"  + 공개 범위 변경: {spec['visibility']}")
        if not dry_run:
            gh(
                "project",
                "edit",
                str(number),
                "--owner",
                owner,
                "--visibility",
                spec["visibility"].upper(),
            )
    else:
        print(f"  = 공개 범위 이미 {spec['visibility']}")

    # 레포 연결이 이미 되어 있는지 gh로 조회하는 방법은 확인하지 못했다.
    # 이미 연결된 상태에서 다시 link하면 어떻게 되는지는 Step 2 실행 때 확인한다.
    print(f"  + 레포 연결: {repo}")
    if not dry_run:
        gh("project", "link", str(number), "--owner", owner, "--repo", repo)
    return number


def sync_issues(repo: str, issues: list[dict], project_number: int | None, dry_run: bool) -> None:
    """이슈를 yaml 순서대로 만들고 프로젝트에 넣는다. 제목이 같은 이슈가 있으면 건너뛴다."""
    owner = repo.split("/")[0]
    # state=all: 닫힌 이슈도 있는 것으로 본다 (완료한 이슈를 다시 만들지 않도록).
    existing = {
        i["title"]: i["url"]
        for i in gh_json(
            "issue",
            "list",
            "-R",
            repo,
            "--state",
            "all",
            "--limit",
            str(LIST_LIMIT),
            "--json",
            "title,url",
        )
    }

    # 프로젝트에 이미 들어 있는 이슈 URL. 같은 이슈를 두 번 넣지 않기 위해 먼저 조회한다.
    in_project: set[str] = set()
    if project_number is not None:
        items = gh_json(
            "project",
            "item-list",
            str(project_number),
            "--owner",
            owner,
            "--limit",
            str(LIST_LIMIT),
            "--format",
            "json",
        )["items"]
        in_project = {(it.get("content") or {}).get("url") for it in items} - {None}

    for issue in issues:
        url = existing.get(issue["title"])
        if url:
            print(f"  = 이슈 있음: {issue['title']} ({url})")
        else:
            print(f"  + 이슈 생성: {issue['title']}  [{', '.join(issue['labels'])}]")
            if not dry_run:
                args = [
                    "issue",
                    "create",
                    "-R",
                    repo,
                    "--title",
                    issue["title"],
                    "--body",
                    issue_body(issue),
                    "--milestone",
                    issue["milestone"],
                ]
                for label in issue["labels"]:
                    args += ["--label", label]
                # gh issue create는 만든 이슈의 URL을 표준출력 마지막 줄에 찍는다.
                url = gh(*args).strip().splitlines()[-1]
                print(f"    → {url}")

        if url and url in in_project:
            continue
        print("    + 프로젝트에 추가")
        if not dry_run and project_number is not None and url:
            gh("project", "item-add", str(project_number), "--owner", owner, "--url", url)


def main() -> None:
    parser = argparse.ArgumentParser(description="issues.yaml → GitHub 라벨·마일스톤·프로젝트·이슈")
    parser.add_argument("--dry-run", action="store_true", help="조회만 하고 아무것도 만들지 않는다")
    parser.add_argument("--repo", default=DEFAULT_REPO, help=f"대상 레포 (기본 {DEFAULT_REPO})")
    args = parser.parse_args()

    plan = load_plan(PLAN_PATH)
    mode = "DRY-RUN (아무것도 만들지 않음)" if args.dry_run else "실행"
    print(f"[{mode}] 대상 레포: {args.repo}\n")

    # 순서가 중요하다: 이슈가 라벨·마일스톤·프로젝트를 참조하므로 그것들을 먼저 만든다.
    print("1) 라벨")
    sync_labels(args.repo, plan["labels"], args.dry_run)
    print("2) 마일스톤")
    sync_milestones(args.repo, plan["milestones"], args.dry_run)
    print("3) 프로젝트")
    number = sync_project(args.repo, plan["project"], args.dry_run)
    print("4) 이슈")
    sync_issues(args.repo, plan["issues"], number, args.dry_run)
    print("\n완료.")


if __name__ == "__main__":
    main()
