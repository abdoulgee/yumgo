"""Invitation preview, accept and reject."""

from fastapi import APIRouter, Path

from app.core.deps import CurrentUser, DbSession, OptionalUser
from app.core.realtime import manager
from app.models.enums import STATUS_LABELS
from app.schemas import EscrowDetail, InvitePreview
from app.schemas.chat import MessageRead
from app.services import chat as chat_service
from app.services import escrows as escrow_service
from app.services import invites as invite_service

router = APIRouter(prefix="/api/invites", tags=["invites"])

TokenPath = Path(min_length=16, max_length=64)


@router.get("/{token}", response_model=InvitePreview)
def preview(token: str, db: DbSession, current_user: OptionalUser) -> InvitePreview:
    """Escrow details behind an invitation link.

    Deliberately readable without a session so the invited person can see what
    they are being asked to join before creating an account. Accepting still
    requires logging in.
    """
    return invite_service.preview_invite(db, token, current_user)


@router.post("/{token}/accept", response_model=EscrowDetail)
def accept(token: str, db: DbSession, current_user: CurrentUser) -> EscrowDetail:
    """Take the seller seat. Moves the escrow to Waiting Funding."""
    escrow, member, notice = invite_service.accept_invite(db, token, current_user)

    manager.broadcast_sync(
        escrow.id,
        {
            "type": "status",
            "status": escrow.status.value,
            "status_label": STATUS_LABELS[escrow.status],
            "message": MessageRead.from_message(notice).model_dump(mode="json"),
        },
    )

    db.refresh(escrow)
    unread = chat_service.unread_count(db, escrow.id, member)
    return escrow_service.detail(escrow, member, unread, db)


@router.post("/{token}/reject", status_code=200)
def reject(token: str, db: DbSession, current_user: CurrentUser) -> dict[str, str]:
    """Decline the invitation. The buyer can issue a new link afterwards."""
    escrow = invite_service.reject_invite(db, token, current_user)

    chat_service.post_system(
        db,
        escrow.id,
        f"{current_user.display_username} declined the invitation to join as Seller.",
    )
    return {"detail": "Invitation declined."}
