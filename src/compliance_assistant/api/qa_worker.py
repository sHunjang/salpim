"""LLM 작업을 한 줄로 세워 하나씩 처리한다.

왜 필요한지:
    - 웹 서버는 요청을 여러 스레드에서 처리하지만, MLX 모델은 불러온 스레드에서만 써야 안전하다
    - 동시에 두 답을 쓰면 메모리가 두 배로 든다
    그래서 스레드 하나가 모델을 불러오고 모든 질문을 차례로 처리한다.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from threading import BoundedSemaphore

from compliance_assistant.routing.assistant import Assistant, Reply

log = logging.getLogger(__name__)
MAX_WAITING = 4  # 답 하나에 몇 초가 걸린다. 더 쌓이면 기다리게 하지 않고 바로 알린다


class Busy(Exception):
    """기다리는 질문이 너무 많다."""


class NotReady(Exception):
    """모델을 불러오는 중이거나 불러오지 못했다."""


class QaWorker:
    def __init__(self, load: Callable[[], Assistant]) -> None:
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qa")
        self._slots = BoundedSemaphore(MAX_WAITING)
        # 서버가 켜지는 것을 막지 않게, 불러오기도 이 스레드에서 한다
        self._service: Future[Assistant] = self._thread.submit(load)
        self._service.add_done_callback(_log_failure)

    def ask(self, question: str, tool: str | None = None) -> Reply:
        if not self._service.done() or self._service.exception():
            raise NotReady
        if not self._slots.acquire(blocking=False):
            raise Busy
        try:
            return self._thread.submit(self._service.result().ask, question, tool).result()
        finally:
            self._slots.release()

    def close(self) -> None:
        self._thread.shutdown(wait=False, cancel_futures=True)


def _log_failure(loaded: Future[Assistant]) -> None:
    if not loaded.cancelled() and (error := loaded.exception()):
        log.error("질의응답 모델을 불러오지 못했습니다", exc_info=error)
