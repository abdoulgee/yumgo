"""The chat WebSocket.

Protocol — client to server:
    {"type": "message", "body": "..."}   send a text message
    {"type": "typing",  "is_typing": true}
    {"type": "read"}                     mark everything read as of now
    {"type": "ping"}                     keepalive

Server to client:
    {"type": "ready",    "you": {...}, "online": [...], "receipts": [...]}
    {"type": "message",  "message": {...}}
    {"type": "presence", "online": [...]}
    {"type": "typing",   "username": "...", "role_label": "...", "is_typing": bool}
    {"type": "read",     "username": "...", "role": "...", "last_read_at": "..."}
    {"type": "status",   "status": "...", "status_label": "...", "message": {...}}
    {"type": "error",    "detail": "..."}
    {"type": "pong"}
"""

import asyncio
import logging
import uuid

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.core.realtime import Connection, manager
from app.core.security import decode_ws_ticket
from app.database import SessionLocal
from app.models import User
from app.models.enums import ROLE_LABELS
from app.schemas.chat import MessageRead
from app.services import chat as chat_service
from app.services import escrows as escrow_service
from app.services.errors import EscrowError

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])

# Close codes (4000+ is the application-defined range).
WS_UNAUTHORIZED = 4401
WS_FORBIDDEN = 4403
WS_NOT_FOUND = 4404

MAX_BODY_LENGTH = 4000


def _in_session(fn, *args, **kwargs):
    """Run a callable with its own short-lived database session."""
    db = SessionLocal()
    try:
        return fn(db, *args, **kwargs)
    finally:
        db.close()


async def run_db(fn, *args, **kwargs):
    """Execute blocking database work off the event loop.

    SQLAlchemy's sync session would otherwise stall every other socket in the
    process for the duration of the query.
    """
    return await asyncio.to_thread(_in_session, fn, *args, **kwargs)


def _authorize(db: Session, escrow_id: uuid.UUID, user_id: int):
    """Resolve the user and their seat, or raise. Returns plain data only.

    ORM instances are bound to the session that loaded them, so only detached
    primitives cross back to the socket handler.
    """
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None

    escrow = escrow_service.get_escrow(db, escrow_id)
    member = escrow.member_for(user.id)
    if member is None:
        return None

    return {
        "user_id": user.id,
        "username": user.display_username,
        "role": member.role,
    }


@router.websocket("/api/ws/escrows/{escrow_id}")
async def escrow_chat(
    websocket: WebSocket,
    escrow_id: uuid.UUID,
    ticket: str = Query(..., min_length=16),
) -> None:
    user_id = decode_ws_ticket(ticket, str(escrow_id))
    if user_id is None:
        await websocket.close(code=WS_UNAUTHORIZED, reason="Invalid or expired chat ticket.")
        return

    try:
        identity = await run_db(_authorize, escrow_id, user_id)
    except EscrowError:
        await websocket.close(code=WS_NOT_FOUND, reason="Escrow not found.")
        return

    if identity is None:
        await websocket.close(code=WS_FORBIDDEN, reason="You are not a member of this escrow.")
        return

    await websocket.accept()
    connection = Connection(
        websocket=websocket,
        user_id=identity["user_id"],
        username=identity["username"],
        role=identity["role"],
    )
    await manager.connect(escrow_id, connection)

    try:
        receipts = await run_db(_load_receipts, escrow_id)
        await manager.send(
            connection,
            {
                "type": "ready",
                "you": connection.identity(),
                "online": manager.online(escrow_id),
                "receipts": receipts,
            },
        )
        # Everyone else learns this member came online.
        await manager.broadcast(
            escrow_id,
            {"type": "presence", "online": manager.online(escrow_id)},
            exclude=connection.id,
        )

        await _receive_loop(websocket, escrow_id, connection)

    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001 - never let one socket take down the room
        logger.exception("Unhandled error in escrow chat socket")
    finally:
        await manager.disconnect(escrow_id, connection)
        await manager.broadcast(
            escrow_id, {"type": "presence", "online": manager.online(escrow_id)}
        )


async def _receive_loop(
    websocket: WebSocket, escrow_id: uuid.UUID, connection: Connection
) -> None:
    while True:
        payload = await websocket.receive_json()
        if not isinstance(payload, dict):
            continue
        event = payload.get("type")

        if event == "ping":
            await manager.send(connection, {"type": "pong"})

        elif event == "message":
            await _handle_message(escrow_id, connection, payload.get("body", ""))

        elif event == "typing":
            # Ephemeral: relayed to the others, never stored.
            await manager.broadcast(
                escrow_id,
                {
                    "type": "typing",
                    "username": connection.username,
                    "role_label": ROLE_LABELS[connection.role],
                    "is_typing": bool(payload.get("is_typing")),
                },
                exclude=connection.id,
            )

        elif event == "read":
            timestamp = await run_db(_mark_read, escrow_id, connection.user_id)
            if timestamp:
                await manager.broadcast(
                    escrow_id,
                    {
                        "type": "read",
                        "username": connection.username,
                        "role": connection.role.value,
                        "last_read_at": timestamp,
                    },
                )


async def _handle_message(escrow_id: uuid.UUID, connection: Connection, body: str) -> None:
    if not isinstance(body, str) or not body.strip():
        await manager.send(connection, {"type": "error", "detail": "Message cannot be empty."})
        return
    if len(body) > MAX_BODY_LENGTH:
        await manager.send(
            connection,
            {"type": "error", "detail": f"Message is too long ({MAX_BODY_LENGTH} characters maximum)."},
        )
        return

    try:
        message = await run_db(_persist_message, escrow_id, connection.user_id, body)
    except EscrowError as error:
        await manager.send(connection, {"type": "error", "detail": error.message})
        return

    await manager.broadcast(escrow_id, {"type": "message", "message": message})


# --- database callables (each runs in its own session, off the loop) --------


def _persist_message(db: Session, escrow_id: uuid.UUID, user_id: int, body: str) -> dict:
    user = db.get(User, user_id)
    escrow = escrow_service.get_escrow(db, escrow_id)
    member = escrow.member_for(user_id)
    if member is None:
        raise EscrowError("You are not a member of this escrow.")

    # Re-checked on every message: membership or status may have changed since
    # the socket was opened.
    escrow = escrow_service.refresh_expiry(db, escrow)

    message = chat_service.post_text(db, escrow, member, body)
    return MessageRead.from_message(message).model_dump(mode="json")


def _mark_read(db: Session, escrow_id: uuid.UUID, user_id: int) -> str | None:
    escrow = escrow_service.get_escrow(db, escrow_id)
    member = escrow.member_for(user_id)
    if member is None:
        return None
    return chat_service.mark_read(db, member).isoformat()


def _load_receipts(db: Session, escrow_id: uuid.UUID) -> list[dict]:
    escrow = escrow_service.get_escrow(db, escrow_id)
    return [receipt.model_dump(mode="json") for receipt in chat_service.read_receipts(db, escrow)]
