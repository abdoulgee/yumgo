"""Chat persistence, attachments and read receipts.

Messages are never deleted — the transcript is part of the escrow's audit
trail and is what a dispute is decided on.
"""

import mimetypes
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.core.sanitize import clean_line, clean_text
from app.core.timeutils import utcnow
from app.models import ChatMessage, Escrow, EscrowMember
from app.models.enums import ROLE_LABELS, MessageKind
from app.schemas.chat import MessageRead, ReadReceipt
from app.services.errors import EscrowError, NotFound

#: Only raster image formats a browser will render inline, identified by the
#: file's own leading bytes. `imghdr` was removed from the stdlib in 3.13, and
#: sniffing explicitly is clearer about exactly what is accepted.
IMAGE_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)

EXTENSIONS: dict[str, str] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
}

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 100


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


def _base_query():
    return select(ChatMessage).options(joinedload(ChatMessage.sender))


def load_history(
    db: Session,
    escrow_id: uuid.UUID,
    viewer_id: int,
    *,
    before: datetime | None = None,
    limit: int = DEFAULT_PAGE_SIZE,
) -> tuple[list[MessageRead], datetime | None, bool]:
    """Return `(messages_oldest_first, next_cursor, has_more)`.

    Paginates backwards from `before` so opening a room loads the most recent
    page and scrolling up walks into the past.
    """
    limit = max(1, min(limit, MAX_PAGE_SIZE))

    query = _base_query().where(ChatMessage.escrow_id == escrow_id)
    if before is not None:
        query = query.where(ChatMessage.created_at < before)

    # Fetch one extra row to detect whether an older page exists.
    rows = db.scalars(query.order_by(ChatMessage.created_at.desc()).limit(limit + 1)).all()

    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = rows[-1].created_at if (rows and has_more) else None

    messages = [MessageRead.from_message(row, viewer_id) for row in reversed(rows)]
    return messages, next_cursor, has_more


def get_message(db: Session, escrow_id: uuid.UUID, message_id: uuid.UUID) -> ChatMessage:
    message = db.scalar(
        _base_query().where(ChatMessage.id == message_id, ChatMessage.escrow_id == escrow_id)
    )
    if message is None:
        raise NotFound("Message not found.")
    return message


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def post_text(db: Session, escrow: Escrow, member: EscrowMember, body: str) -> ChatMessage:
    # Length is checked against what was submitted, before sanitising —
    # otherwise stripping markup could shrink a huge payload under the limit
    # and the sender would get no feedback about what was dropped.
    if len(body or "") > 4000:
        raise EscrowError("Message is too long (4000 characters maximum).")

    # The WebSocket path does not go through a Pydantic schema, so this is
    # where socket traffic gets the same cleaning as an HTTP request body.
    body = clean_text(body, allow_newlines=True)
    if not body:
        raise EscrowError("Message cannot be empty.")

    message = ChatMessage(
        escrow_id=escrow.id,
        sender_id=member.user_id,
        sender_role=member.role,
        kind=MessageKind.TEXT,
        body=body,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def post_system(db: Session, escrow_id: uuid.UUID, body: str, commit: bool = True) -> ChatMessage:
    """A notice from the platform itself — no sender, rendered centred."""
    message = ChatMessage(
        escrow_id=escrow_id,
        sender_id=None,
        sender_role=None,
        kind=MessageKind.SYSTEM,
        body=clean_text(body, allow_newlines=True),
    )
    db.add(message)
    if commit:
        db.commit()
        db.refresh(message)
    return message


# ---------------------------------------------------------------------------
# Attachments
# ---------------------------------------------------------------------------


def attachment_root() -> Path:
    return Path(settings.upload_dir).resolve()


def detect_image_mime(data: bytes) -> str | None:
    """Identify the image format from the file's own bytes.

    The browser-supplied Content-Type is attacker-controlled and never
    trusted: an HTML file renamed to `.png` would otherwise be stored and
    later served back to another member.
    """
    for signature, mime in IMAGE_SIGNATURES:
        if data.startswith(signature):
            return mime
    # WebP is a RIFF container: "RIFF" <4-byte size> "WEBP".
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def post_image(
    db: Session,
    escrow: Escrow,
    member: EscrowMember,
    data: bytes,
    original_name: str,
    caption: str = "",
) -> ChatMessage:
    if not data:
        raise EscrowError("The uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes // (1024 * 1024)
        raise EscrowError(f"Images must be {limit_mb} MB or smaller.")

    mime = detect_image_mime(data)
    if mime is None:
        raise EscrowError("Only PNG, JPEG, GIF and WebP images can be attached.")

    extension = EXTENSIONS.get(mime) or mimetypes.guess_extension(mime) or ".bin"

    # Generated filename, never the user's — no path traversal, no collisions.
    relative = Path(str(escrow.id)) / f"{uuid.uuid4().hex}{extension}"
    destination = attachment_root() / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)

    message = ChatMessage(
        escrow_id=escrow.id,
        sender_id=member.user_id,
        sender_role=member.role,
        kind=MessageKind.IMAGE,
        body=clean_text(caption, allow_newlines=True)[:4000],
        attachment_path=str(relative),
        attachment_name=Path(original_name).name[:255] or "image",
        attachment_mime=mime,
        attachment_size=len(data),
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def attachment_file(message: ChatMessage) -> Path:
    """Resolve a stored attachment, refusing anything outside the upload root."""
    if not message.attachment_path:
        raise NotFound("This message has no attachment.")

    root = attachment_root()
    path = (root / message.attachment_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise NotFound("Attachment file is missing.")
    return path


# ---------------------------------------------------------------------------
# Read receipts
# ---------------------------------------------------------------------------


def mark_read(db: Session, member: EscrowMember, when: datetime | None = None) -> datetime:
    timestamp = when or utcnow()
    member.last_read_at = timestamp
    db.commit()
    return timestamp


def read_receipts(db: Session, escrow: Escrow) -> list[ReadReceipt]:
    """Where each member has read up to, for the "Seen by" line."""
    receipts: list[ReadReceipt] = []
    for member in escrow.members:
        if member.last_read_at is None or member.user is None:
            continue
        receipts.append(
            ReadReceipt(
                username=member.user.display_username,
                role=member.role,
                role_label=ROLE_LABELS[member.role],
                last_read_at=member.last_read_at,
            )
        )
    return receipts


def unread_count(db: Session, escrow_id: uuid.UUID, member: EscrowMember) -> int:
    conditions = [
        ChatMessage.escrow_id == escrow_id,
        or_(ChatMessage.sender_id.is_(None), ChatMessage.sender_id != member.user_id),
    ]
    if member.last_read_at is not None:
        conditions.append(ChatMessage.created_at > member.last_read_at)
    return db.scalar(select(func.count(ChatMessage.id)).where(*conditions)) or 0
