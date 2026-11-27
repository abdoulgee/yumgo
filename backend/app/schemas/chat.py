"""Chat request/response schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.core.sanitize import clean_text

from app.models.enums import ROLE_LABELS, MemberRole, MessageKind


class MessageRead(BaseModel):
    id: uuid.UUID
    escrow_id: uuid.UUID
    kind: MessageKind
    body: str
    sender: str | None
    sender_role: MemberRole | None
    sender_role_label: str | None
    is_mine: bool = False
    attachment_url: str | None = None
    attachment_name: str | None = None
    attachment_mime: str | None = None
    attachment_size: int | None = None
    created_at: datetime

    is_hidden: bool = False

    @classmethod
    def from_message(cls, message, viewer_id: int | None = None) -> "MessageRead":
        # A moderated message keeps its place in the transcript — removing it
        # would leave an unexplained gap — but its content is withheld.
        if getattr(message, "is_hidden", False):
            return cls(
                id=message.id,
                escrow_id=message.escrow_id,
                kind=message.kind,
                body="This message was removed by an Escrow Admin.",
                sender=message.sender.display_username if message.sender else None,
                sender_role=message.sender_role,
                sender_role_label=(
                    ROLE_LABELS[message.sender_role] if message.sender_role else None
                ),
                is_mine=viewer_id is not None and message.sender_id == viewer_id,
                is_hidden=True,
                created_at=message.created_at,
            )

        attachment_url = (
            f"/api/escrows/{message.escrow_id}/messages/{message.id}/attachment"
            if message.attachment_path
            else None
        )
        return cls(
            id=message.id,
            escrow_id=message.escrow_id,
            kind=message.kind,
            body=message.body,
            sender=message.sender.display_username if message.sender else None,
            sender_role=message.sender_role,
            sender_role_label=ROLE_LABELS[message.sender_role] if message.sender_role else None,
            is_mine=viewer_id is not None and message.sender_id == viewer_id,
            attachment_url=attachment_url,
            attachment_name=message.attachment_name,
            attachment_mime=message.attachment_mime,
            attachment_size=message.attachment_size,
            is_hidden=False,
            created_at=message.created_at,
        )


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)

    @field_validator("body")
    @classmethod
    def sanitize_body(cls, value: str) -> str:
        cleaned = clean_text(value, allow_newlines=True)
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        return cleaned


class MessageHistory(BaseModel):
    """A page of history, ordered oldest-first for direct rendering."""

    items: list[MessageRead]
    #: Cursor for the next older page; null when the start has been reached.
    next_before: datetime | None = None
    has_more: bool = False


class ReadReceipt(BaseModel):
    username: str
    role: MemberRole
    role_label: str
    last_read_at: datetime


class ChatTicket(BaseModel):
    ticket: str
    expires_in: int
