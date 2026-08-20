"""全局运行时状态：后台任务控制、状态、日志缓冲。

控制面板通过该模块启动/停止 apply、reply 任务，并读取运行日志。
"""
from __future__ import annotations

import threading
from collections import deque
from pathlib import Path


class RuntimeState:
    def __init__(self, log_path: str = "data/runtime.log") -> None:
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._current_job: str | None = None
        self._chunks: deque[str] = deque(maxlen=4000)
        self._log_path = Path(log_path)
        self._log_path.parent.mkdir(parents=True, exist_ok=True)

    def start_job(self, name: str) -> bool:
        """启动一个任务，若已有任务在运行则返回 False。"""
        with self._lock:
            if self._current_job is not None:
                return False
            self._stop.clear()
            self._current_job = name
            return True

    def finish_job(self) -> None:
        with self._lock:
            self._current_job = None

    def request_stop(self) -> None:
        self._stop.set()

    def is_stop_requested(self) -> bool:
        return self._stop.is_set()

    def append(self, text: str) -> None:
        self._chunks.append(text)
        try:
            with open(self._log_path, "a", encoding="utf-8") as f:
                f.write(text)
        except Exception:
            pass

    def log(self, msg: str) -> None:
        self.append(msg + "\n")

    def get_logs(self) -> str:
        return "".join(self._chunks)

    def status(self) -> dict:
        with self._lock:
            return {
                "job": self._current_job,
                "running": self._current_job is not None,
                "stopping": self._stop.is_set(),
            }


runtime = RuntimeState()
