"""로컬 LLM에게 학습 문장을 쓰게 하는 스크립트 (이슈 #49, 맥 전용).

실행: uv run --group train scripts/generate_training_data.py

순서:
    1) 라벨마다 상황(병원, 학교, 쇼핑몰…)을 바꿔 가며 문장을 8개씩 쓰게 한다
    2) 쓴 그대로 data/processed/training_raw.jsonl에 저장한다
    3) 고르고 거르는 일은 scripts/select_training_data.py가 한다

왜 로컬 LLM이 쓰는가:
    Claude가 쓴 문장으로 다른 모델을 학습시켜도 되는지가 분명하지 않다 (결정 021).
    그래서 문장은 모두 이 모델이 쓰고, 라벨은 "무엇을 쓰라고 시켰는지"를 그대로 쓴다.
    사람이나 Claude가 문장이나 라벨을 고치지 않는다.
"""

# ruff: noqa: E501  (지시문을 줄로 나누면 읽기 어렵다)
from __future__ import annotations

import json
import re
import time
from pathlib import Path

RAW = Path("data/processed/training_raw.jsonl")
PER_PROMPT = 8
BATCH = 6  # 한 번에 함께 쓰게 할 요청 수
SEED = 49

SYSTEM = "너는 한국어 예문을 쓰는 작가다. 회사, 사람, 상품의 이름과 실제 연락처는 쓰지 않는다."

# 시킬 내용. 라벨의 경계가 드러나게 "무엇이 주된 내용인지"를 적는다
CLAUSES = {
    "purpose": "개인정보를 왜 이용하는지(처리 목적)를 알리는 문장",
    "items": "어떤 개인정보를 받는지(수집 항목)를 늘어놓는 문장",
    "retention": "개인정보를 언제까지 보관하는지(보유 기간)를 알리는 문장",
    "third_party": "다른 사업자나 기관이 자기 목적으로 쓰도록 개인정보를 제공한다고 알리는 문장",
    "outsourcing": "배송, 상담, 전산 관리 같은 우리 업무를 대신할 업체에 개인정보 처리를 맡긴다고 알리는 문장",
    "destruction": "개인정보를 어떤 절차와 방법으로 없애는지(파기)를 알리는 문장",
    "rights": "이용자나 보호자가 열람, 정정, 삭제, 동의 철회를 요구할 권리와 그 방법을 알리는 문장",
    "officer": "개인정보 보호책임자나 담당 부서와 문의처를 알리는 문장. 연락처는 02-000-0000이나 privacy@example.com만 쓴다",
    "auto_collect": "쿠키 같은 자동 수집 장치를 쓴다는 사실이나 그것을 거부하는 방법을 알리는 문장",
    "safety": "암호화, 접근 권한 관리, 직원 교육처럼 개인정보를 안전하게 지키는 조치를 알리는 문장",
    "sensitive": "건강, 종교, 정치 성향 같은 민감정보가 다른 사람에게 공개될 수 있다는 점과 비공개로 바꾸는 방법을 알리는 문장",
    "pseudonym": "통계나 연구를 위해 가명정보로 바꿔 처리하는 일을 알리는 문장",
    "other": "처리방침에 함께 실리지만 개인정보를 어떻게 다루는지는 알려 주지 않는 문장(인사말, 시행일, 개정 안내, 용어 설명, 다른 사이트 링크 안내, 상담 기관 안내 등)",
}
CLAUSE_PLACES = [
    "온라인 쇼핑몰, 격식 있는 문장",
    "동네 병원이나 약국, 친절한 말투",
    "학교나 학원, 짧은 문장",
    "공공기관이나 도서관, 딱딱한 행정 문체",
    "휴대전화 앱이나 게임, 묻고 답하는 형식",
    "채용이나 행사 신청, 표에서 떼어 온 듯한 짧은 조각",
    "은행이나 보험, 조건이 붙은 긴 문장",
]
TOOLS = {
    "law_search": "개인정보 보호법이나 인공지능 기본법이 무엇을 정했는지 묻는 질문(의무, 권리, 기한, 벌칙, 낱말의 뜻 등)",
    "decision_search": "개인정보 문제로 실제 처분받은 사건이나 법원 판결을 찾아 달라는 요청",
    "policy_check": "자기가 가진 개인정보 처리방침 문서를 살펴봐 달라는 요청",
    "ai_notice_check": "자기 서비스에 적은 'AI를 쓴다' 또는 'AI가 만들었다'는 안내 문구를 봐 달라는 요청",
    "high_impact_check": "자기가 만들거나 쓰는 AI가 법에서 말하는 고영향 인공지능인지 알아봐 달라는 요청",
    "refuse": "개인정보 보호법이나 인공지능 기본법과 관계없는 요청(날씨, 요리, 세금, 이혼, 노동, 다른 나라 법, 번역, 코딩 등 서로 다른 주제)",
}
TOOL_PEOPLE = [
    "가게 사장, 짧은 반말",
    "회사 법무 담당자, 격식 있는 말투",
    "대학생, 편한 존댓말",
    "앱 개발자, 구체적인 상황을 먼저 설명",
    "학부모, 걱정하는 말투",
    "공무원, 간결한 업무 문장",
    "병원 직원, 급한 말투",
    "낱말 몇 개만 적은 검색어 같은 요청",
    "법을 잘 모르는 노인, 돌려 말하는 말투",
    "스타트업 대표, 배경과 요청을 함께 적은 두 문장",
]


def prompts() -> list[tuple[str, str, str]]:
    """(과제, 라벨, 지시문) 목록."""
    ask = "한 줄에 하나씩 번호를 붙여 {n}개만 쓴다. 서로 다른 내용과 표현으로 쓰고, 설명은 덧붙이지 않는다."
    ask = ask.format(n=PER_PROMPT)
    result = []
    for label, what in CLAUSES.items():
        for place in CLAUSE_PLACES:
            text = f"개인정보 처리방침에 들어갈 문장을 쓴다.\n내용: {what}\n상황과 말투: {place}\n{ask}"
            result.append(("clause_type", label, text))
    for label, what in TOOLS.items():
        for person in TOOL_PEOPLE:
            text = f"상담 창에 입력할 만한 글을 쓴다.\n내용: {what}\n쓰는 사람: {person}\n{ask}"
            result.append(("tool_choice", label, text))
    return result


def read_lines(text: str) -> list[str]:
    """번호가 붙은 줄만 읽는다. 토큰 제한에 걸려 끊겼을 수 있는 마지막 줄은 부르는 쪽에서 뺀다."""
    found = re.findall(r"^\s*\d+[.)]\s*(.+?)\s*$", text, re.M)
    return [re.sub(r"\*\*", "", line).strip("\"'“” ") for line in found]


def main() -> None:
    import mlx.core as mx
    from benchmark_llm import MODELS
    from mlx_lm import batch_generate, load
    from mlx_lm.sample_utils import make_sampler

    repo, revision = MODELS["gemma-4-e4b"]
    model, tokenizer = load(repo, revision=revision)
    mx.random.seed(SEED)
    # 늘 가장 그럴듯한 말만 고르면 비슷한 문장이 나온다. 조금 무작위로 고르게 한다
    sampler = make_sampler(temp=0.9, top_p=0.95)
    jobs, rows, start = prompts(), [], time.perf_counter()
    limit = 60 * PER_PROMPT
    for at in range(0, len(jobs), BATCH):
        part = jobs[at : at + BATCH]
        tokens = [
            tokenizer.apply_chat_template(
                [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}],
                add_generation_prompt=True,
                enable_thinking=False,
            )
            for _, _, text in part
        ]
        answers = batch_generate(model, tokenizer, tokens, max_tokens=limit, sampler=sampler).texts
        for (task, label, _), answer in zip(part, answers, strict=True):
            lines = read_lines(answer)
            if len(tokenizer.encode(answer)) >= limit - 1:
                lines = lines[:-1]
            rows += [{"task": task, "label": label, "text": line} for line in lines]
        print(f"{at + len(part)}/{len(jobs)} 문장 {len(rows)}", flush=True)
    RAW.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    print(f"{len(rows)}문장, {time.perf_counter() - start:.0f}초 → {RAW}")


if __name__ == "__main__":
    main()
