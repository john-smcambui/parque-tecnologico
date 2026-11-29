"""Limitador de requisições em memória (janela deslizante). Exige 1 único worker do uvicorn."""
import threading
import time
from collections import defaultdict, deque


class SlidingWindow:
    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_purge = time.monotonic()

    def hit(self, key: str, limit: int, window_s: int) -> tuple[bool, int]:
        """Registra um acesso. Devolve (permitido, segundos_para_tentar_de_novo)."""
        now = time.monotonic()
        with self._lock:
            if now - self._last_purge > 120:
                self._purge(now)
            q = self._hits[key]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                return False, max(1, int(window_s - (now - q[0])) + 1)
            q.append(now)
            return True, 0

    def _purge(self, now: float) -> None:
        for k in [k for k, q in self._hits.items() if not q or now - q[-1] > 600]:
            del self._hits[k]
        self._last_purge = now

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindow()
