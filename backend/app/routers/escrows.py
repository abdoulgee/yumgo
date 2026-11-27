"""Escrow CRUD, dashboard listing and lifecycle actions."""

import uuid

from fastapi import APIRouter, Query, status

from app.core.deps import CurrentUser, DbSession
from app.core.realtime import manager
from app.models import ChatMessage, Escrow
from app.models.enums import STATUS_LABELS, Currency, EscrowStatus, MemberRole
from app.schemas import (
    EscrowActionRequest,
    EscrowCreate,
    EscrowDetail,
    EscrowSummary,
    InviteLink,
    Page,
)
from app.schemas.chat import MessageRead
from app.services import chat as chat_service
from app.services import escrows as escrow_service
from app.services import invites as invite_service

router = APIRouter(prefix="/api/escrows", tags=["escrows"])


@router.post("", response_model=EscrowDetail, status_code=status.HTTP_201_CREATED)
def create_escrow(payload: EscrowCreate, db: DbSession, current_user: CurrentUser) -> EscrowDetail:
    """Create an escrow. The creator becomes the Buyer automatically."""
    escrow = escrow_service.create_escrow(db, current_user, payload)
    return escrow_service.detail(escrow, escrow.member_for(current_user.id), 0, db)


@router.get("", response_model=Page[EscrowSummary])
def list_escrows(
    db: DbSession,
    current_user: CurrentUser,
    tab: str = Query("all", pattern="^(all|pending|completed|cancelled)$"),
    escrow_status: EscrowStatus | None = Query(None, alias="status"),
    currency: Currency | None = None,
    role: MemberRole | None = None,
    q: str = Query("", max_length=120),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
) -> Page[EscrowSummary]:
    """The dashboard list: tabs, search, filters and pagination."""
    items, total, pages = escrow_service.list_escrows(
        db,
        current_user,
        tab=tab,
        status=escrow_status,
        currency=currency,
        role=role,
        query=q,
        page=page,
        page_size=page_size,
    )
    return Page[EscrowSummary](
        items=items,
        total=total,
        page=min(page, pages),
        page_size=page_size,
        pages=pages,
    )


@router.get("/{escrow_id}", response_model=EscrowDetail)
def get_escrow(escrow_id: uuid.UUID, db: DbSession, current_user: CurrentUser) -> EscrowDetail:
    escrow, member = escrow_service.get_escrow_for_user(db, escrow_id, current_user)
    unread = chat_service.unread_count(db, escrow.id, member)
    return escrow_service.detail(escrow, member, unread, db)


@router.post("/{escrow_id}/actions/{action}", response_model=EscrowDetail)
def perform_action(
    escrow_id: uuid.UUID,
    action: str,
    payload: EscrowActionRequest,
    db: DbSession,
    current_user: CurrentUser,
) -> EscrowDetail:
    """Advance the escrow: `fund`, `complete` or `cancel`."""
    escrow, member = escrow_service.get_escrow_for_user(db, escrow_id, current_user)
    escrow, notice, _transaction = escrow_service.perform_action(
        db, escrow, member, action, payload.note, tx_hash=payload.tx_hash
    )

    _broadcast_status(escrow, notice)

    member = escrow.member_for(current_user.id)
    unread = chat_service.unread_count(db, escrow.id, member)
    return escrow_service.detail(escrow, member, unread, db)


@router.post("/{escrow_id}/invite", response_model=InviteLink, status_code=status.HTTP_201_CREATED)
def reissue_invite(escrow_id: uuid.UUID, db: DbSession, current_user: CurrentUser) -> InviteLink:
    """Revoke the current invitation link and issue a fresh one."""
    escrow, _ = escrow_service.get_escrow_for_user(db, escrow_id, current_user)
    return invite_service.issue_invite(db, escrow, current_user)


def _broadcast_status(escrow: Escrow, notice: ChatMessage) -> None:
    """Push the new status and its system message to everyone in the room."""
    manager.broadcast_sync(
        escrow.id,
        {
            "type": "status",
            "status": escrow.status.value,
            "status_label": STATUS_LABELS[escrow.status],
            "message": MessageRead.from_message(notice).model_dump(mode="json"),
        },
    )
