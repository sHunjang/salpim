"""모델이 쓴 답을 라벨로 읽는다.

한 줄 요약:
    모델의 답에서 라벨 이름을 찾고, 시킨 대로 라벨 한 단어만 답했는지도 함께 알려 준다.

왜 두 가지를 따로 보는가:
    "retention"이라고만 답하면 코드가 바로 쓸 수 있다. "정답은 retention입니다"는 뜻은 맞아도
    형식을 어긴 것이다. 틀린 이유가 이해력인지 형식인지 나누어 봐야 고칠 방법이 보인다.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

INVALID = "(라벨 없음)"  # 라벨을 하나로 정할 수 없는 답. 채점할 때는 틀린 답이 된다


def read_label(answer: str, labels: Iterable[str]) -> tuple[str, bool]:
    """(찾은 라벨, 라벨 한 단어만 답했는지)를 돌려준다.

    1) 앞뒤 공백을 뺀 답이 라벨과 똑같으면 그대로 쓴다 (형식을 지킨 답)
    2) 아니면 답 안에서 라벨 이름을 찾는다. 딱 한 종류만 나올 때만 인정한다
       두 종류가 나오면 무엇을 골랐는지 알 수 없으므로 INVALID다. 유리하게 골라 주지 않는다
    """
    names = set(labels)
    text = answer.strip()
    if text in names:
        return text, True
    # 영문자와 밑줄이 이어진 덩어리만 단어로 본다. "retention입니다"처럼 조사가 붙어도 찾는다
    found = names & set(re.findall(r"[a-z_]+", text.lower()))
    return (found.pop(), False) if len(found) == 1 else (INVALID, False)
