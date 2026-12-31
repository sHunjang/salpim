---
paths:
  - "src/compliance_assistant/training/**"
  - "training/**"
  - "scripts/*training_data.py"
  - "scripts/benchmark_llm.py"
  - "scripts/measure_llm_memory.py"
  - "scripts/compare_answers.py"
  - "docs/training-data.md"
---

# 학습 데이터·LoRA

- 학습 문장은 로컬 LLM(`google/gemma-4-E4B-it`)이 쓴다. **Claude가 쓴 문장은 채점에만 쓰고 학습에 넣지 않는다**(2026-12-24 사용자 결정, 이용 조건이 분명하지 않음). 라벨도 Claude가 고치지 않는다.
- 설정은 검증 문장으로만 정하고, 채점용 문장은 마지막에 한 번만 쓴다.
- LoRA는 그래디언트 체크포인트를 켠다(10.79 → 6.26 GiB). 모델은 한 번에 하나만 돌린다.
- 임베딩 방식보다 나을 때만 서비스에 넣는다. 아니면 결과와 이유를 기록한다.
- MLX는 `uv sync --group train`으로 설치한다. 그냥 `uv sync`를 하면 지워진다.
- 학습은 `scripts/train_lora.py`로 한다. `mlx_lm.lora` 명령은 입력에 `<|think|>`를 넣어 답할 때와 형식이 달라진다.
- 시험 410문장은 #50에서 채점했다. 결과를 보고 다시 학습하면 새 시험 문장이 필요하다. LoRA는 서비스에 넣지 않았다(결정 022).
