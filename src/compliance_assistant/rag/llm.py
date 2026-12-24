"""맥의 GPU로 로컬 LLM을 돌린다 (mlx-lm). 설치: uv sync --group train

Linux 서버에서는 MLX를 쓸 수 없다. 배포(6주차)에서 같은 모양의 llama.cpp용 클래스를 더한다.
"""

from __future__ import annotations

from typing import Any

MODEL_ID = "mlx-community/gemma-4-e4b-it-4bit"  # 결정 006
REVISION = "475b9088d29754a3379866cf5aeb6b41acd313c2"
MAX_TOKENS = 500


class MlxGenerator:
    def __init__(self) -> None:
        from huggingface_hub import snapshot_download
        from mlx_lm import load

        # 이미 받은 파일의 위치만 찾는다. 없으면 내려받지 않고 오류를 낸다
        path = snapshot_download(MODEL_ID, revision=REVISION, local_files_only=True)
        loaded: Any = load(path)
        self.model, self.tokenizer = loaded[0], loaded[1]

    def generate(self, instructions: str, prompt: str) -> tuple[str, bool]:
        from mlx_lm import stream_generate

        messages = [
            {"role": "system", "content": instructions},
            {"role": "user", "content": prompt},
        ]
        tokens = self.tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, enable_thinking=False
        )
        # 늘 확률이 가장 높은 토큰을 고른다. 같은 질문에는 같은 답이 나온다
        parts = list(stream_generate(self.model, self.tokenizer, tokens, max_tokens=MAX_TOKENS))
        return "".join(p.text for p in parts), parts[-1].finish_reason == "length"
