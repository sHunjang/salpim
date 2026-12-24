"""개인정보 마스킹이 얼마나 찾고, 얼마나 잘못 가리는지 잰다.

실행: uv run scripts/eval_pii.py [--save eval/reports/이름.json]

- 찾은 비율: 가려야 할 값 가운데 글자 하나도 남기지 않고 가린 비율
- 잘못 가린 비율: 개인정보가 없는 문장 가운데 하나라도 가린 문장의 비율
- 법령 조각과 평가 질문에는 개인정보가 없으므로, 가린 것이 있으면 모두 잘못이다
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from compliance_assistant.security.pii import find_pii

SENTENCES = Path("eval/dataset/pii.jsonl")
# data/processed는 레포에 없으므로, 없으면 건너뛰고 그렇게 적는다
CLEAN = {
    "법령 조각": Path("data/processed/chunks.jsonl"),
    "법령 질문(조정용)": Path("eval/dataset/law_qa.jsonl"),
    "결정례 질문": Path("eval/dataset/decision_qa.jsonl"),
}


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def score(rows: list[dict]) -> dict:
    total, hit, right_kind = Counter(), Counter(), 0
    missed, wrong = [], []
    for row in rows:
        found = find_pii(row["text"])
        expected = []
        for a in row["answers"]:
            start = row["text"].index(a["value"])
            end = start + len(a["value"])
            expected.append((start, end))
            total[a["kind"]] += 1
            cover = [f for f in found if f.start <= start and end <= f.end]
            if cover:
                hit[a["kind"]] += 1
                right_kind += cover[0].kind == a["kind"]
            else:
                missed.append(f"{row['id']}:{a['kind']}")
        # 정답과 전혀 겹치지 않는 것을 가렸으면 잘못 가린 것이다
        if any(all(f.end <= s or e <= f.start for s, e in expected) for f in found):
            wrong.append(row["id"])
    clean = [r["id"] for r in rows if not r["answers"]]
    return {
        "values": sum(total.values()),
        "found": sum(hit.values()),
        "right_kind": right_kind,
        "by_kind": {k: [hit[k], n] for k, n in total.items()},
        "missed": missed,
        "clean_sentences": len(clean),
        "wrongly_masked_clean": [i for i in wrong if i in clean],
        "wrongly_masked_other": [i for i in wrong if i not in clean],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()

    result = score(read(SENTENCES))
    result["clean_texts"] = {}
    for name, path in CLEAN.items():
        if path.exists():
            texts = [r.get("text") or r["question"] for r in read(path)]
            result["clean_texts"][name] = [sum(bool(find_pii(t)) for t in texts), len(texts)]
        else:
            result["clean_texts"][name] = "파일 없음, 재지 않음"
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.save:
        args.save.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()
