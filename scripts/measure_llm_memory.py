"""긴 조문을 읽을 때와 LoRA 학습 때의 최대 GPU 메모리를 재는 스크립트 (이슈 #19).

한 줄 요약:
    짧은 문장만 넣은 benchmark_llm.py로는 알 수 없는 "실제로 쓸 때의 메모리"를 잰다.

실행 방법 (한 번에 하나만, 맥 전용):
    uv run --group train scripts/measure_llm_memory.py rag     # 조문 5개를 읽고 답하기
    uv run --group train scripts/measure_llm_memory.py lora    # LoRA 학습 몇 걸음

규칙:
    - 작은 조건부터 키우고, 다음 조건이 STOP_GIB를 넘을 것 같으면 돌리지 않는다
      (한도에 닿으면 맥 전체가 느려지고, 그때 잰 시간도 믿을 수 없다)
    - LoRA는 메모리만 잰다. 글은 법령 조문이고 학습한 결과는 저장하지 않는다
    - 법령 원문은 결과 파일에 넣지 않는다
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import date
from functools import partial
from pathlib import Path

import mlx.core as mx
from benchmark_llm import GIB, MODELS

CHUNKS = Path("data/processed/chunks.jsonl")
STOP_GIB = 11.0  # GPU 권장 한도 13.32 GiB에서 다른 앱이 쓸 몫을 남긴 값
TOP_K = 5
ASK = (
    "아래 조문만 근거로 질문에 한국어로 답한다. 근거가 된 조문 번호를 함께 적는다. "
    "조문에 없는 내용은 모른다고 답한다."
)


def peak_gib() -> float:
    return round(mx.get_peak_memory() / GIB, 2)


def reset() -> None:
    """앞 조건이 남긴 임시 메모리를 비우고 최댓값 기록을 0부터 다시 시작한다."""
    mx.clear_cache()
    mx.reset_peak_memory()


def measure_rag(model, tokenizer) -> list[dict]:
    """질문 3개는 실제로 검색해서 답하게 하고, 그다음 입력을 4천, 8천 토큰으로 늘려 본다."""
    import torch
    from mlx_lm import stream_generate

    from compliance_assistant.rag.evalset import load_questions
    from compliance_assistant.rag.retrieval import (
        DEFAULT_MODEL,
        EMBEDDING_MODELS,
        Embedder,
        build_index,
        load_chunk_rows,
        open_client,
        search,
    )

    rows = load_chunk_rows(CHUNKS)
    by_id = {r["chunk_id"]: r for r in rows}
    embedder = Embedder(EMBEDDING_MODELS[DEFAULT_MODEL])
    embedder.encode_queries([ASK])
    # PyTorch가 알려 주는 값은 이 프로그램이 쓰는 GPU 메모리 전체라서 LLM(MLX) 몫도 들어 있다.
    # 그대로 더하면 LLM을 두 번 세게 되므로 MLX가 쓰는 만큼을 뺀다
    ours = mx.get_active_memory() + mx.get_cache_memory()
    embedding = round((torch.mps.driver_allocated_memory() - ours) / GIB, 2)
    print(f"임베딩 모델이 따로 쓰는 GPU 메모리 {embedding} GiB")
    index = build_index(open_client(), "memory", rows, embedder)
    torch.mps.empty_cache()  # 색인할 때만 쓴 임시 메모리를 돌려준다

    def run(name: str, context: str, question: str, max_tokens: int) -> dict:
        messages = [{"role": "user", "content": f"{ASK}\n\n{context}\n\n질문: {question}"}]
        prompt = tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, enable_thinking=False
        )
        reset()
        t0, first, last, text = time.perf_counter(), None, None, ""
        for last in stream_generate(model, tokenizer, prompt, max_tokens=max_tokens):
            first = first or time.perf_counter() - t0  # 첫 글자가 나오기까지 기다리는 시간
            text += last.text
        result = {
            "case": name,
            "prompt_tokens": len(prompt),
            "answer_tokens": last.generation_tokens,
            "peak_gib": peak_gib(),
            "embedding_gib": embedding,
            "with_embedding_gib": round(peak_gib() + embedding, 2),
            "first_token_seconds": round(first, 1),
            "tokens_per_second": round(last.generation_tps, 1),
            "finish": last.finish_reason,
        }
        # 답변에는 조문 문구가 섞이므로 화면에만 보여 주고 결과 파일에는 넣지 않는다
        print(json.dumps(result, ensure_ascii=False), "\n   답:", text.replace("\n", " "))
        return result

    results = []
    questions = load_questions(Path("eval/dataset/law_qa.jsonl"))
    for q in questions[:3]:
        hits = search(index, embedder, q.question, TOP_K)
        context = "\n\n".join(by_id[h.chunk_id]["text"] for h in hits)
        result = run(q.id, context, q.question, 300)
        result["found"] = [h.chunk_id for h in hits]
        print("   찾은 조문:", result["found"])
        results.append(result)
    law = tokenizer.encode("\n\n".join(r["text"] for r in rows), add_special_tokens=False)
    for size in (4000, 8000):
        if results[-1]["with_embedding_gib"] > STOP_GIB:
            print(f"{STOP_GIB} GiB를 넘어 {size}토큰은 건너뜀")
            break
        results.append(run(f"{size}토큰", tokenizer.decode(law[:size]), questions[0].question, 100))
    return results


def measure_lora(model, tokenizer) -> list[dict]:
    """mlx-lm 기본 설정(뒤쪽 16개 층, rank 8, Adam)으로 조건마다 2걸음씩 학습한다."""
    import mlx.nn as nn
    import mlx.optimizers as optim
    from mlx_lm.tuner.trainer import default_loss, grad_checkpoint
    from mlx_lm.tuner.utils import linear_to_lora_layers

    rows = [json.loads(line)["text"] for line in CHUNKS.read_text(encoding="utf-8").splitlines()]
    law = tokenizer.encode("\n\n".join(rows), add_special_tokens=False)
    model.freeze()  # 원래 가중치는 고정하고, 새로 붙인 작은 LoRA 층만 학습한다
    linear_to_lora_layers(model, 16, {"rank": 8, "dropout": 0.0, "scale": 20.0})
    model.train()

    results = []
    # 첫 조건이 우리 과제(약 250토큰)와 비슷하다. 뒤의 조건은 조문을 넣어 학습할 때를 본다
    for save_memory in (False, True):
        previous = None  # (토큰 수, 최대 메모리). 다음 조건을 추정하는 데 쓴다
        if save_memory:
            # 중간 계산을 버렸다가 필요할 때 다시 계산한다. 메모리는 줄고 시간은 늘어난다
            grad_checkpoint(model.layers[0])
        for batch, length in ((4, 256), (1, 1024), (4, 512), (1, 2048), (4, 1024)):
            optimizer = optim.Adam(learning_rate=1e-5)
            value_and_grad = nn.value_and_grad(model, default_loss)
            state = [model.state, optimizer.state]

            # mlx-lm의 학습 코드처럼 한 걸음을 통째로 컴파일한다. 메모리 사용량이 달라지기 때문이다
            @partial(mx.compile, inputs=state, outputs=state)
            def step(tokens, lengths, value_and_grad=value_and_grad, optimizer=optimizer):
                (loss, _), grads = value_and_grad(model, tokens, lengths)
                optimizer.update(model, grads)
                return loss

            need = batch * length
            if previous:
                # 가중치 몫은 그대로고 나머지는 토큰 수에 비례해 는다고 본다
                base = mx.get_active_memory() / GIB
                guess = base + (previous[1] - base) * need / previous[0]
                if guess > STOP_GIB:
                    print(f"{batch}x{length}: 약 {guess:.1f} GiB로 추정되어 건너뜀", flush=True)
                    results.append(
                        {
                            "batch": batch,
                            "length": length,
                            "grad_checkpoint": save_memory,
                            "skipped_estimate_gib": round(guess, 1),
                        }
                    )
                    continue
            tokens = mx.array(law[:need]).reshape(batch, length)
            lengths = mx.array([[0, length]] * batch)
            reset()
            seconds = []
            for _ in range(2):
                t0 = time.perf_counter()
                loss = step(tokens, lengths)
                mx.eval(state, loss)
                seconds.append(time.perf_counter() - t0)
            result = {
                "batch": batch,
                "length": length,
                "grad_checkpoint": save_memory,
                "peak_gib": peak_gib(),
                "step_seconds": round(min(seconds), 2),
                "loss": round(loss.item(), 2),
            }
            print(json.dumps(result), flush=True)
            results.append(result)
            previous = (need, result["peak_gib"])
    return results


def main() -> None:
    from mlx_lm import load

    ap = argparse.ArgumentParser(description="실사용 메모리 측정 (이슈 #19)")
    ap.add_argument("mode", choices=["rag", "lora"])
    ap.add_argument("--model", choices=MODELS, default="gemma-4-e4b")
    ap.add_argument("--out", type=Path, default=Path("eval/reports"))
    args = ap.parse_args()

    repo, revision = MODELS[args.model]
    model, tokenizer = load(repo, revision=revision)
    results = (measure_rag if args.mode == "rag" else measure_lora)(model, tokenizer)
    limit = round(mx.device_info()["max_recommended_working_set_size"] / GIB, 2)
    report = {"repo": repo, "revision": revision, "gpu_limit_gib": limit, "results": results}
    path = args.out / f"{date.today().isoformat()}-memory-{args.mode}-{args.model}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"GPU 권장 한도 {limit} GiB / 저장: {path}")


if __name__ == "__main__":
    main()
