"""처리방침 점검 규칙을 시험 문서로 채점한다.

사용: uv run scripts/eval_policy.py [dev|final|model|blind]

model은 로컬 LLM이 쓴 글이라 규칙을 만들 때 모르던 말투다.
blind는 model을 보고 규칙을 고친 뒤 새로 만든 글이다.
final과 blind는 문서별 결과를 보여 주지 않는다. 틀린 곳을 보고 규칙을 고치면 시험이 아니기 때문이다.
"""

import json
import sys
from pathlib import Path

from compliance_assistant.checkers.policy import FOUND, MANUAL, MISSING, check_policy, load_rules


def main() -> None:
    split = sys.argv[1] if len(sys.argv) > 1 else "dev"
    rows = map(json.loads, Path("eval/dataset/policy_docs.jsonl").read_text().splitlines())
    rules = [r for r in load_rules() if not r.manual]
    right = total = missed = present = false_found = absent = 0
    for row in (r for r in rows if r["split"] == split):
        items = check_policy(row["text"]).items
        for rule, item in zip(load_rules(), items, strict=True):
            if rule.manual:
                continue
            want = FOUND if rule.ref in row["found"] else MANUAL if rule.optional else MISSING
            if rule.contact and row["contact_missing"]:
                want = MANUAL
            total += 1
            right += item.status == want
            present += want == FOUND
            missed += want == FOUND and item.status != FOUND
            absent += want != FOUND
            false_found += want != FOUND and item.status == FOUND
            if item.status != want and split in ("dev", "model"):
                print(f"{row['id']} {rule.ref} {rule.name}: 정답 {want}, 결과 {item.status}")
    print(f"{split}: 항목 {len(rules)}개, 판정 {right}/{total} 맞음")
    print(f"  있는데 못 찾음 {missed}/{present}, 없는데 찾았다고 함 {false_found}/{absent}")


if __name__ == "__main__":
    main()
