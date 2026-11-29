"""Avisos em tempo real por WebSocket: o servidor só diz "algo mudou"; a página recarrega os dados."""
import asyncio
import json
import logging

from fastapi import WebSocket

log = logging.getLogger("parque.realtime")


class Hub:
    def __init__(self):
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, ws: WebSocket) -> None:
        self.loop = asyncio.get_running_loop()
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def _broadcast(self, message: str) -> None:
        for ws in list(self.clients):
            try:
                await ws.send_text(message)
            except Exception:
                self.clients.discard(ws)

    def notify(self, event: dict | None = None) -> None:
        """Pode ser chamado de qualquer thread (monitor, SNTP, endpoints síncronos)."""
        if not self.clients or not self.loop:
            return
        payload = json.dumps(event or {"type": "changed"})
        try:
            asyncio.run_coroutine_threadsafe(self._broadcast(payload), self.loop)
        except Exception:
            log.exception("Falha ao notificar WebSocket")


hub = Hub()
