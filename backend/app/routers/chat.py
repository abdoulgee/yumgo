"""Chat history, image upload, attachment delivery and read receipts."""

import uuid
from datetime import datetime

from fastapi import APIRouter, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.config import settings
from app.core.deps import CurrentUser, DbSession
from app.core.realtime import manager
from app.core.security import create_ws_ticket
from app.schemas.chat import ChatTicket, MessageHistory, MessageRead, ReadReceipt
from app.services import chat as chat_service
from app.services import escrows as escrow_service
from app.services.errors import EscrowError

router = APIRouter(prefix="/api/escrows", tags=["chat"])


@router.get("/{escrow_id}/messages", response_model=MessageHistory)
def get_messages(
    escrow_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
    before: datetime | None = Query(None, description="Cursor: return messages older than this"),
    limit: int = Query(chat_service.DEFAULT_PAGE_SIZE, ge=1, le=chat_service.MAX_PAGE_SIZE),
) -> MessageHistory:
    """Previous messages, newest page first. Loaded whenever a member opens the room."""
    escrow, member = escrow_service.get_escrow_for_user(db, escrow_id, current_user)

    items, next_before, has_more = chat_service.load_history(
        db, escrow.id, current_user.id, before=before, limit=limit
    )
    return MessageHistory(items=items, next_before=next_before, has_more=has_more)


@router.post(
    "/{escrow_id}/messages/image",
    response_model=MessageRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_image(
    escrow_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
    file: UploadFile = File(...),
    caption: str = Form(""),
) -> MessageRead:
    """Attach an image to the conversation.

    Images go over HTTP rather than the WebSocket — binary framing plus the
    upload-size limit is far simpler to enforce here — and the resulting
    message is then broadcast to the room like any other.
    """
    escrow, member = escrow_service.get_escrow_for_user(db, escrow_id, current_user)

    # Read with a hard ceiling so an oversized upload cannot exhaust memory.
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes // (1024 * 1024)
        raise EscrowError(f"Images must be {limit_mb} MB or smaller.")

    message = chat_service.post_image(
        db, escrow, member, data, file.filename or "image", caption
    )
    payload = MessageRead.from_message(message)

    manager.broadcast_sync(
        escrow.id, {"type": "message", "message": payload.model_dump(mode="json")}
    )
    return payload


@router.get("/{escrow_id}/messages/{message_id}/attachment")
def get_attachment(
    escrow_id: uuid.UUID, message_id: uuid.UUID, db: DbSession, current_user: CurrentUser
) -> FileResponse:
    """Serve an attachment to escrow members only.

    Uploads are deliberately not served from a static directory — membership
    is checked on every fetch, so a leaked filename does not leak the image.
    """
    escrow_service.get_escrow_for_user(db, escrow_id, current_user)
    message = chat_service.get_message(db, escrow_id, message_id)
    path = chat_service.attachment_file(message)

    return FileResponse(
        path,
        media_type=message.attachment_mime or "application/octet-stream",
        filename=message.attachment_name or path.name,
        headers={
            # Never let a browser sniff a stored file into something executable.
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; img-src 'self'",
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.post("/{escrow_id}/read", response_model=list[ReadReceipt])
def mark_read(escrow_id: uuid.UUID, db: DbSession, current_user: CurrentUser) -> list[ReadReceipt]:
    """Mark the conversation read up to now and tell the room."""
    escrow, member = escrow_service.get_escrow_for_user(db, escrow_id, current_user)
    timestamp = chat_service.mark_read(db, member)

    manager.broadcast_sync(
        escrow.id,
        {
            "type": "read",
            "username": current_user.display_username,
            "role": member.role.value,
            "last_read_at": timestamp.isoformat(),
        },
    )
    db.refresh(escrow)
    return chat_service.read_receipts(db, escrow)


@router.get("/{escrow_id}/receipts", response_model=list[ReadReceipt])
def get_receipts(
    escrow_id: uuid.UUID, db: DbSession, current_user: CurrentUser
) -> list[ReadReceipt]:
    escrow, _ = escrow_service.get_escrow_for_user(db, escrow_id, current_user)
    return chat_service.read_receipts(db, escrow)


@router.post("/{escrow_id}/chat/ticket", response_model=ChatTicket)
def issue_chat_ticket(
    escrow_id: uuid.UUID, db: DbSession, current_user: CurrentUser
) -> ChatTicket:
    """Mint a short-lived credential for opening the chat WebSocket."""
    escrow_service.get_escrow_for_user(db, escrow_id, current_user)
    ticket, expires_in = create_ws_ticket(current_user.id, str(escrow_id))
    return ChatTicket(ticket=ticket, expires_in=expires_in)
