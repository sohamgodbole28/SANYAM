"""WebSocket connection manager for live snapshots and scan progress."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import WebSocket

log = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self.active: dict[str, list[WebSocket]] = {}

    async def connect(self, ws: WebSocket, channel: str) -> None:
        await ws.accept()
        self.active.setdefault(channel, []).append(ws)

    def disconnect(self, ws: WebSocket, channel: str) -> None:
        if channel in self.active:
            self.active[channel] = [x for x in self.active[channel] if x != ws]
            if not self.active[channel]:
                del self.active[channel]

    async def broadcast(self, channel: str, event: dict[str, Any]) -> None:
        dead = []
        for ws in list(self.active.get(channel, [])):
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws, channel)


manager = ConnectionManager()
