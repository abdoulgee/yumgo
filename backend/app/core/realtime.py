"""In-process WebSocket hub for escrow chat rooms.

One room per escrow. The manager tracks live sockets so it can broadcast
messages, presence and typing without touching the database.

Scope: this holds state in the process, so it is correct for a single worker.
Running multiple workers needs the broadcast to go through Redis pub/sub (or
similar) instead — see the deployment notes in the README.
"""

import asyncio
import logging
import uuid
from dataclasses import dataclass, field

from fastapi import WebSocket

from app.models.enums import ROLE_LABELS, MemberRole

logger = logging.getLogger(__name__)


@dataclass
class Connection:
    websocket: WebSocket
    user_id: int
    username: str
    role: MemberRole
    id: uuid.UUID = field(default_factory=uuid.uuid4)

    def identity(self) -> dict:
        return {
            "username": self.username,
            "role": self.role.value,
            "role_label": ROLE_LABELS[self.role],
        }


class ConnectionManager:
    def __init__(self) -> None:
        self._rooms: dict[uuid.UUID, dict[uuid.UUID, Connection]] = {}
        self._lock = asyncio.Lock()
        # Captured at startup so synchronous request handlers running in the
        # threadpool can still schedule a broadcast onto the event loop.
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Attach the hub to a freshly started application.

        Rooms and the lock are rebuilt rather than carried over: a connection
        registered against a previous loop can never be written to again, and
        a lock left held by a task that died with that loop would block every
        later connect and disconnect.
        """
        self._loop = loop
        self._rooms = {}
        self._lock = asyncio.Lock()

    # --- membership ------------------------------------------------------

    async def connect(self, room: uuid.UUID, connection: Connection) -> None:
        async with self._lock:
            self._rooms.setdefault(room, {})[connection.id] = connection

    async def disconnect(self, room: uuid.UUID, connection: Connection) -> None:
        async with self._lock:
            room_connections = self._rooms.get(room)
            if not room_connections:
                return
            room_connections.pop(connection.id, None)
            if not room_connections:
                self._rooms.pop(room, None)

    def online(self, room: uuid.UUID) -> list[dict]:
        """Distinct users currently connected, one entry each."""
        seen: dict[int, dict] = {}
        for connection in self._rooms.get(room, {}).values():
            seen.setdefault(connection.user_id, connection.identity())
        return list(seen.values())

    def is_online(self, room: uuid.UUID, user_id: int) -> bool:
        return any(c.user_id == user_id for c in self._rooms.get(room, {}).values())

    # --- sending ---------------------------------------------------------

    async def send(self, connection: Connection, payload: dict) -> None:
        try:
            await connection.websocket.send_json(payload)
        except Exception:  # noqa: BLE001 - a dead socket must not break the room
            logger.debug("Dropping message to a closed socket", exc_info=True)

    async def broadcast(
        self, room: uuid.UUID, payload: dict, exclude: uuid.UUID | None = None
    ) -> None:
        connections = list(self._rooms.get(room, {}).values())
        if not connections:
            return
        await asyncio.gather(
            *(self.send(c, payload) for c in connections if c.id != exclude),
            return_exceptions=True,
        )

    def broadcast_sync(self, room: uuid.UUID, payload: dict) -> None:
        """Broadcast from synchronous code (HTTP handlers in the threadpool).

        Fire-and-forget: a realtime hiccup must never fail the HTTP request
        that triggered it, since the change is already committed.
        """
        if self._loop is None or self._loop.is_closed():
            return
        try:
            asyncio.run_coroutine_threadsafe(self.broadcast(room, payload), self._loop)
        except RuntimeError:  # pragma: no cover - loop shutting down
            logger.debug("Event loop unavailable for broadcast", exc_info=True)


manager = ConnectionManager()
