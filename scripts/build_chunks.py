"""저장해 둔 법령 본문을 검색용 청크로 바꿔 파일로 저장하는 실행 스크립트.

한 줄 요약:
    data/raw/laws/ 의 법령 본문을 읽어 조문 단위로 나누고, data/processed/chunks.jsonl 에 저장한다.

실제로 나누는 일은 src/compliance_assistant/rag/chunking.py 가 한다. 이 파일은 읽고, 저장하고,
요약을 보여 주는 얇은 껍데기다. 서버를 부르지 않으므로 OC가 필요 없다.

실행 방법:
    uv run scripts/build_chunks.py                   # 기본 (최대 1200자)
    uv run scripts/build_chunks.py --max-chars 800   # 조각 크기를 바꿔 비교할 때

처리 순서:
    1) manifest.json(수집 기록)에서 법령 목록을 읽는다
    2) 본문 파일의 지문(SHA-256)이 기록과 같은지 확인한다 → 다르면 멈춘다
    3) 법령마다 청크를 만들고, ID가 겹치지 않는지 확인한다
    4) 모두 성공했을 때만 저장한다

저장 형식은 JSONL(한 줄에 청크 하나)이다. 한 줄씩 읽을 수 있고, 두 결과를 줄 단위로 비교하기 쉽다.
data/processed/ 는 git이 무시하므로 법령 원문은 레포에 올라가지 않는다.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from statistics import median

from compliance_assistant.ingest.law_collect import MANIFEST_NAME, file_sha256
from compliance_assistant.rag.chunking import MAX_CHARS, Chunk, build_chunks

DEFAULT_INPUT = Path("data/raw/laws")
DEFAULT_OUTPUT = Path("data/processed/chunks.jsonl")


def load_chunks(input_dir: Path, max_chars: int) -> list[Chunk]:
    """manifest에 적힌 법령을 모두 읽어 청크 목록을 만든다.

    왜 폴더의 파일을 전부 읽지 않는가: 시험 삼아 받은 파일이 섞일 수 있다.
    수집 기록에 있고 지문까지 같은 파일만 쓰면, 이 청크가 어떤 원문에서 나왔는지 확실하다.
    """
    manifest_path = input_dir / MANIFEST_NAME
    if not manifest_path.exists():
        raise SystemExit(
            f"{manifest_path} 가 없습니다. 먼저 scripts/collect_laws.py 를 실행하세요."
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    chunks: list[Chunk] = []
    for law in manifest["laws"]:
        path = input_dir / law["body"]["file"]
        if not path.exists() or file_sha256(path) != law["body"]["sha256"]:
            raise SystemExit(f"{path.name} 이 없거나 수집 기록과 내용이 다릅니다. 다시 수집하세요.")
        chunks.extend(build_chunks(json.loads(path.read_text(encoding="utf-8")), max_chars))

    # ID가 겹치면 나중에 벡터 DB에서 한쪽이 다른 쪽을 조용히 덮어쓴다
    if len({c.chunk_id for c in chunks}) != len(chunks):
        raise SystemExit("청크 ID가 겹칩니다. chunking.py를 확인하세요.")
    return chunks


def save_jsonl(chunks: list[Chunk], path: Path) -> None:
    """청크를 한 줄에 하나씩 저장한다.

    default=str: JSON에는 날짜 형식이 없어서 "2026-09-11" 글자로 바꾼다.
    임시 파일에 다 쓴 뒤 이름을 바꾼다. 도중에 멈춰도 반쯤 쓰인 결과가 남지 않는다.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    with temp.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(asdict(chunk), ensure_ascii=False, default=str) + "\n")
    temp.replace(path)


def print_summary(chunks: list[Chunk], max_chars: int) -> None:
    """법령별 개수와 길이를 보여 준다. 조문 내용은 보여 주지 않는다."""
    for name in dict.fromkeys(c.law_name for c in chunks):  # 나온 순서대로, 중복 없이
        group = [c for c in chunks if c.law_name == name]
        articles = {(c.article_no, c.branch_no) for c in group}
        split = {(c.article_no, c.branch_no) for c in group if "#" in c.chunk_id}
        print(f"[{group[0].law_id}] {name}")
        print(f"  조문 {len(articles)}개 → 청크 {len(group)}개 (나뉜 조문 {len(split)}개)")
    lengths = [len(c.text) for c in chunks]
    print(f"\n전체 {len(chunks)}개 / 최소 {min(lengths)}자, 중앙값 {median(lengths):.0f}자", end="")
    print(f", 최대 {max(lengths)}자")
    if over := [c.chunk_id for c in chunks if len(c.text) > max_chars]:
        print(f"⚠ {max_chars}자를 넘는 청크 {len(over)}개 (나눌 곳이 없는 긴 문장): {over[:5]}")


def main() -> None:
    ap = argparse.ArgumentParser(description="법령 본문을 조문 단위 청크로 변환 (이슈 #5)")
    ap.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="수집한 법령 폴더")
    ap.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="저장할 파일")
    ap.add_argument("--max-chars", type=int, default=MAX_CHARS, help="조각 하나의 최대 글자 수")
    args = ap.parse_args()
    if args.max_chars <= 0:
        ap.error("--max-chars는 0보다 커야 합니다")

    chunks = load_chunks(args.input, args.max_chars)
    if not chunks:
        raise SystemExit("만들어진 청크가 없습니다. manifest.json을 확인하세요.")
    save_jsonl(chunks, args.output)
    print_summary(chunks, args.max_chars)
    print(f"저장: {args.output}")


if __name__ == "__main__":
    main()
