"""WebSocket kopmalarına dayanıklı analiz oturumları.

Analiz, bağlantıdan bağımsız bir asyncio görevinde çalışır; olaylar oturum
deposuna yazılır. Yeniden bağlanan istemci aynı session_id ile kaldığı yerden
olayları tekrar alabilir.
"""

import asyncio
from dataclasses import dataclass, field


@dataclass
class DebateSession:
    session_id: str
    user_id: str
    ticker: str
    status: str = "running"          # running | completed | failed
    events: list = field(default_factory=list)
    queues: set = field(default_factory=set)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    task: asyncio.Task | None = None

    async def emit(self, event: dict) -> None:
        async with self.lock:
            idx = len(self.events)
            self.events.append(event)
            queues = list(self.queues)
        for q in queues:
            q.put_nowait((idx, event))

    async def attach(self) -> tuple[list, asyncio.Queue]:
        q: asyncio.Queue = asyncio.Queue()
        async with self.lock:
            self.queues.add(q)
            snapshot = list(self.events)
        return snapshot, q

    def detach(self, q: asyncio.Queue) -> None:
        self.queues.discard(q)


_sessions: dict[str, DebateSession] = {}
_sessions_lock = asyncio.Lock()


async def get_or_create(session_id: str, user_id: str, ticker: str) -> tuple[DebateSession, bool]:
    async with _sessions_lock:
        existing = _sessions.get(session_id)
        if existing:
            return existing, False
        session = DebateSession(session_id=session_id, user_id=user_id, ticker=ticker)
        _sessions[session_id] = session
        return session, True


def get(session_id: str) -> DebateSession | None:
    return _sessions.get(session_id)


def clear() -> None:
    _sessions.clear()
