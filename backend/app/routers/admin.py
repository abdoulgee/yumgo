"""Admin API.

Every route is behind `require_staff`, and every state change writes an audit
entry. Auditing lives here rather than in the service layer so it stays next
to the decision it records — an action that is easy to take without leaving a
trace is a design flaw in an escrow platform.
"""

import uuid

from fastapi import APIRouter, Query, Request, status

from app.core.deps import DbSession, StaffUser
from app.core.realtime import manager
from app.core.sanitize import clean_line
from app.core.timeutils import utcnow
from app.models import ChatMessage, User
from app.models.enums import (
    AuditAction,
    Currency,
    EscrowStatus,
    MemberRole,
    NotificationKind,
    TransactionKind,
    TransactionStatus,
)
from app.schemas import Page
from app.schemas.admin import (
    AdminEscrowRead,
    AdminStats,
    AdminUserRead,
    AuditLogRead,
    ModeratedMessageRead,
    RejectionRequest,
    TransactionReview,
    WalletRead,
    WalletUpdate,
)
from app.schemas.chat import MessageRead
from app.schemas.escrow import EscrowDetail, TransactionRead
from app.services import admin as admin_service
from app.services import audit as audit_service
from app.services import auth as auth_service
from app.services import chat as chat_service
from app.services import escrows as escrow_service
from app.services import notifications as notification_service
from app.services import payments as payment_service
from app.services.errors import Conflict, Forbidden, NotFound

router = APIRouter(prefix="/api/admin", tags=["admin"])


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------


@router.get("/stats", response_model=AdminStats, summary="Platform statistics")
def stats(db: DbSession, staff: StaffUser) -> AdminStats:
    return admin_service.statistics(db)


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


@router.get("/users", response_model=Page[AdminUserRead], summary="Browse users")
def list_users(
    db: DbSession,
    staff: StaffUser,
    q: str = Query("", max_length=120),
    status_filter: str = Query("all", alias="status", pattern="^(all|active|suspended|staff)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> Page[AdminUserRead]:
    items, total, pages = admin_service.list_users(
        db, search=q, status_filter=status_filter, page=page, page_size=page_size
    )
    return Page[AdminUserRead](
        items=items, total=total, page=min(page, pages), page_size=page_size, pages=pages
    )


def _get_user(db: DbSession, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFound("User not found.")
    return user


@router.post("/users/{user_id}/suspend", response_model=AdminUserRead, summary="Suspend a user")
def suspend_user(
    user_id: int,
    payload: RejectionRequest,
    db: DbSession,
    staff: StaffUser,
    request: Request,
) -> AdminUserRead:
    user = _get_user(db, user_id)
    if user.id == staff.id:
        raise Conflict("You cannot suspend your own account.")
    if user.is_staff:
        raise Conflict("Revoke staff access before suspending this account.")

    user.is_active = False
    user.suspended_at = utcnow()
    user.suspended_reason = clean_line(payload.reason)[:255]
    db.commit()

    # A suspended user must not keep working from an existing session.
    auth_service.revoke_all_for_user(db, user.id)

    audit_service.record(
        db,
        staff,
        AuditAction.SUSPEND_USER,
        target_type="user",
        target_id=user.id,
        summary=f"Suspended {user.display_username}: {user.suspended_reason}",
        request=request,
    )
    db.refresh(user)
    return AdminUserRead.from_user(user)


@router.post("/users/{user_id}/reinstate", response_model=AdminUserRead, summary="Reinstate a user")
def reinstate_user(
    user_id: int, db: DbSession, staff: StaffUser, request: Request
) -> AdminUserRead:
    user = _get_user(db, user_id)
    user.is_active = True
    user.suspended_at = None
    user.suspended_reason = ""
    db.commit()

    audit_service.record(
        db,
        staff,
        AuditAction.REINSTATE_USER,
        target_type="user",
        target_id=user.id,
        summary=f"Reinstated {user.display_username}",
        request=request,
    )
    notification_service.notify(
        db,
        user.id,
        kind=NotificationKind.SYSTEM,
        title="Your account has been reinstated",
        body="You can sign in and use Yumgo again.",
    )
    db.refresh(user)
    return AdminUserRead.from_user(user)


@router.post("/users/{user_id}/staff", response_model=AdminUserRead, summary="Grant or revoke staff")
def set_staff(
    user_id: int,
    grant: bool,
    db: DbSession,
    staff: StaffUser,
    request: Request,
) -> AdminUserRead:
    user = _get_user(db, user_id)
    if user.id == staff.id and not grant:
        # Removing your own access is how an organisation locks itself out.
        raise Conflict("You cannot revoke your own staff access.")

    user.is_staff = grant
    db.commit()

    audit_service.record(
        db,
        staff,
        AuditAction.GRANT_STAFF if grant else AuditAction.REVOKE_STAFF,
        target_type="user",
        target_id=user.id,
        summary=f"{'Granted' if grant else 'Revoked'} staff access for {user.display_username}",
        request=request,
    )
    db.refresh(user)
    return AdminUserRead.from_user(user)


# ---------------------------------------------------------------------------
# Escrows
# ---------------------------------------------------------------------------


@router.get("/escrows", response_model=Page[AdminEscrowRead], summary="Browse escrows")
def list_escrows(
    db: DbSession,
    staff: StaffUser,
    q: str = Query("", max_length=120),
    escrow_status: EscrowStatus | None = Query(None, alias="status"),
    currency: Currency | None = None,
    needs_action: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> Page[AdminEscrowRead]:
    items, total, pages = admin_service.list_escrows(
        db,
        search=q,
        status=escrow_status,
        currency=currency,
        needs_action=needs_action,
        page=page,
        page_size=page_size,
    )
    return Page[AdminEscrowRead](
        items=items, total=total, page=min(page, pages), page_size=page_size, pages=pages
    )


@router.get("/escrows/{escrow_id}", response_model=EscrowDetail, summary="Inspect an escrow")
def get_escrow(escrow_id: uuid.UUID, db: DbSession, staff: StaffUser) -> EscrowDetail:
    """Full detail for staff, whether or not they hold a seat in this escrow."""
    escrow = escrow_service.get_escrow(db, escrow_id)
    member = escrow.member_for(staff.id) or escrow.member_with_role(MemberRole.ADMIN)
    if member is None:
        raise NotFound("Escrow not found.")
    return escrow_service.detail(escrow, member, 0, db)


@router.post(
    "/escrows/{escrow_id}/cancel", response_model=EscrowDetail, summary="Cancel a funded escrow"
)
def cancel_escrow(
    escrow_id: uuid.UUID,
    payload: RejectionRequest,
    db: DbSession,
    staff: StaffUser,
    request: Request,
) -> EscrowDetail:
    """Unwind an escrow the parties can no longer end themselves.

    Once funds are in, cancelling is a staff decision — it implies a refund
    that someone has to actually send.
    """
    escrow = escrow_service.get_escrow(db, escrow_id)
    reason = clean_line(payload.reason)[:255]

    escrow = escrow_service.change_status(
        db, escrow, EscrowStatus.CANCELLED, staff, f"Cancelled by staff: {reason}", commit=False
    )
    notice = chat_service.post_system(
        db,
        escrow.id,
        f"An Escrow Admin cancelled this escrow. Reason: {reason}",
        commit=False,
    )
    notification_service.notify_escrow(
        db,
        escrow,
        kind=NotificationKind.ESCROW_STATUS,
        title=f"{escrow.reference} was cancelled",
        body=f"An Escrow Admin cancelled this escrow. Reason: {reason}",
        commit=False,
    )
    db.commit()
    db.refresh(escrow)
    db.refresh(notice)

    audit_service.record(
        db,
        staff,
        AuditAction.CANCEL_ESCROW,
        target_type="escrow",
        target_id=escrow.id,
        summary=f"Cancelled {escrow.reference}: {reason}",
        request=request,
    )
    _broadcast(escrow, notice)

    member = escrow.member_for(staff.id) or escrow.member_with_role(MemberRole.ADMIN)
    return escrow_service.detail(escrow, member, 0, db)


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------


@router.get(
    "/transactions", response_model=Page[TransactionRead], summary="Browse the transaction log"
)
def list_transactions(
    db: DbSession,
    staff: StaffUser,
    q: str = Query("", max_length=160),
    kind: TransactionKind | None = None,
    tx_status: TransactionStatus | None = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> Page[TransactionRead]:
    rows, total, pages = admin_service.list_transactions(
        db, search=q, kind=kind, status=tx_status, page=page, page_size=page_size
    )
    return Page[TransactionRead](
        items=[TransactionRead.from_transaction(tx) for tx in rows],
        total=total,
        page=min(page, pages),
        page_size=page_size,
        pages=pages,
    )


@router.post(
    "/transactions/{transaction_id}/confirm",
    response_model=TransactionRead,
    summary="Confirm a deposit or release",
)
def confirm_transaction(
    transaction_id: uuid.UUID,
    payload: TransactionReview,
    db: DbSession,
    staff: StaffUser,
    request: Request,
) -> TransactionRead:
    """Record that the money really moved.

    Confirming a deposit is what takes an escrow live; confirming a release
    records that the payout to the seller has actually been sent.
    """
    transaction = payment_service.get_transaction(db, transaction_id)
    escrow = transaction.escrow

    payment_service.confirm_transaction(
        db,
        transaction,
        staff,
        tx_hash=payload.tx_hash,
        address=payload.address,
        note=payload.note,
    )

    if transaction.kind == TransactionKind.DEPOSIT:
        if escrow.status != EscrowStatus.AWAITING_CONFIRMATION:
            raise Conflict(
                f"This escrow is {escrow.status.value.replace('_', ' ').lower()}, "
                "so a deposit cannot be confirmed against it."
            )
        escrow.funded_at = utcnow()
        escrow_service.change_status(
            db,
            escrow,
            EscrowStatus.ACTIVE,
            staff,
            "Deposit confirmed by an Escrow Admin.",
            commit=False,
        )
        body = (
            f"The full payment for {escrow.reference} has been confirmed. "
            "The escrow is now active and the seller can deliver."
        )
        notice = chat_service.post_system(
            db,
            escrow.id,
            f"Escrow Admin {staff.display_username} confirmed the deposit. {body}",
            commit=False,
        )
    else:
        stage = "first 50%" if transaction.stage.value == "FIRST_HALF" else "final 50%"
        body = (
            f"The {stage} payout ({format(transaction.amount, 'f')} "
            f"{transaction.currency.value}) has been sent to the seller."
        )
        notice = chat_service.post_system(
            db,
            escrow.id,
            f"Escrow Admin {staff.display_username} sent the {stage} payout to the seller.",
            commit=False,
        )

    notification_service.notify_escrow(
        db,
        escrow,
        kind=NotificationKind.PAYMENT,
        title=f"{escrow.reference}: payment confirmed",
        body=body,
        commit=False,
    )
    db.commit()
    db.refresh(transaction)
    db.refresh(escrow)
    db.refresh(notice)

    audit_service.record(
        db,
        staff,
        AuditAction.CONFIRM_DEPOSIT
        if transaction.kind == TransactionKind.DEPOSIT
        else AuditAction.CONFIRM_RELEASE,
        target_type="transaction",
        target_id=transaction.id,
        summary=(
            f"Confirmed {transaction.kind.value.lower()} {transaction.reference} "
            f"({format(transaction.amount, 'f')} {transaction.currency.value}) "
            f"on {escrow.reference}"
        ),
        request=request,
    )
    _broadcast(escrow, notice)
    return TransactionRead.from_transaction(transaction)


@router.post(
    "/transactions/{transaction_id}/reject",
    response_model=TransactionRead,
    summary="Reject a deposit or release",
)
def reject_transaction(
    transaction_id: uuid.UUID,
    payload: RejectionRequest,
    db: DbSession,
    staff: StaffUser,
    request: Request,
) -> TransactionRead:
    """The funds did not arrive, or the payout could not be made."""
    transaction = payment_service.get_transaction(db, transaction_id)
    escrow = transaction.escrow
    reason = clean_line(payload.reason)[:500]

    payment_service.reject_transaction(db, transaction, staff, reason=reason)

    if transaction.kind == TransactionKind.DEPOSIT:
        # Send the escrow back so the buyer can try again, rather than
        # stranding it in a state nobody can act on.
        if escrow.status == EscrowStatus.AWAITING_CONFIRMATION:
            escrow_service.change_status(
                db,
                escrow,
                EscrowStatus.WAITING_FUNDING,
                staff,
                f"Deposit not found: {reason}",
                commit=False,
            )
        body = (
            f"The reported payment for {escrow.reference} could not be verified. "
            f"Reason: {reason}"
        )
    else:
        body = f"A release on {escrow.reference} was reversed. Reason: {reason}"

    notice = chat_service.post_system(db, escrow.id, body, commit=False)
    notification_service.notify_escrow(
        db,
        escrow,
        kind=NotificationKind.PAYMENT,
        title=f"{escrow.reference}: payment rejected",
        body=body,
        commit=False,
    )
    db.commit()
    db.refresh(transaction)
    db.refresh(escrow)
    db.refresh(notice)

    audit_service.record(
        db,
        staff,
        AuditAction.REJECT_DEPOSIT
        if transaction.kind == TransactionKind.DEPOSIT
        else AuditAction.REJECT_RELEASE,
        target_type="transaction",
        target_id=transaction.id,
        summary=f"Rejected {transaction.reference} on {escrow.reference}: {reason}",
        request=request,
    )
    _broadcast(escrow, notice)
    return TransactionRead.from_transaction(transaction)


# ---------------------------------------------------------------------------
# Wallets
# ---------------------------------------------------------------------------


@router.get("/wallets", response_model=list[WalletRead], summary="Receiving addresses")
def list_wallets(db: DbSession, staff: StaffUser) -> list[WalletRead]:
    return [WalletRead.from_wallet(wallet) for wallet in payment_service.list_wallets(db)]


@router.put("/wallets/{currency}", response_model=WalletRead, summary="Update a receiving address")
def update_wallet(
    currency: Currency,
    payload: WalletUpdate,
    db: DbSession,
    staff: StaffUser,
    request: Request,
) -> WalletRead:
    """Set the address buyers are told to pay.

    Placeholder addresses in this build — there is no wallet behind them.
    Changing one is high-consequence, so it is audited with the value.
    """
    try:
        wallet = payment_service.update_wallet(
            db,
            currency,
            address=payload.address,
            memo=payload.memo,
            network=payload.network,
            instructions=payload.instructions,
            is_active=payload.is_active,
            actor=staff,
        )
    except ValueError as exc:
        raise Conflict(str(exc)) from exc

    audit_service.record(
        db,
        staff,
        AuditAction.UPDATE_WALLET,
        target_type="wallet",
        target_id=currency.value,
        summary=(
            f"Set {currency.value} address to {wallet.address or '(blank)'} "
            f"({'active' if wallet.is_active else 'inactive'})"
        ),
        request=request,
    )
    return WalletRead.from_wallet(wallet)


# ---------------------------------------------------------------------------
# Chat moderation
# ---------------------------------------------------------------------------


@router.get(
    "/messages", response_model=Page[ModeratedMessageRead], summary="Search chat messages"
)
def list_messages(
    db: DbSession,
    staff: StaffUser,
    q: str = Query("", max_length=200),
    escrow_id: uuid.UUID | None = None,
    hidden_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> Page[ModeratedMessageRead]:
    items, total, pages = admin_service.list_messages(
        db,
        search=q,
        escrow_id=escrow_id,
        hidden_only=hidden_only,
        page=page,
        page_size=page_size,
    )
    return Page[ModeratedMessageRead](
        items=items, total=total, page=min(page, pages), page_size=page_size, pages=pages
    )


@router.post(
    "/messages/{message_id}/hide",
    response_model=ModeratedMessageRead,
    summary="Hide a chat message",
)
def hide_message(
    message_id: uuid.UUID,
    payload: RejectionRequest,
    db: DbSession,
    staff: StaffUser,
    request: Request,
) -> ModeratedMessageRead:
    """Withhold a message from the parties without deleting it.

    The row stays, because the transcript is evidence in a dispute — hiding
    changes what members are shown, not what happened.
    """
    message = db.get(ChatMessage, message_id)
    if message is None:
        raise NotFound("Message not found.")
    if message.kind.value == "SYSTEM":
        raise Conflict("System notices are part of the audit trail and cannot be hidden.")

    reason = clean_line(payload.reason)[:255]
    message.hidden_at = utcnow()
    message.hidden_by_id = staff.id
    message.hidden_reason = reason
    db.commit()

    audit_service.record(
        db,
        staff,
        AuditAction.HIDE_MESSAGE,
        target_type="message",
        target_id=message.id,
        summary=f"Hid a message in {message.escrow.reference}: {reason}",
        request=request,
    )
    manager.broadcast_sync(
        message.escrow_id,
        {"type": "moderation", "message_id": str(message.id), "hidden": True},
    )
    return _moderated(db, message)


@router.post(
    "/messages/{message_id}/restore",
    response_model=ModeratedMessageRead,
    summary="Restore a hidden message",
)
def restore_message(
    message_id: uuid.UUID, db: DbSession, staff: StaffUser, request: Request
) -> ModeratedMessageRead:
    message = db.get(ChatMessage, message_id)
    if message is None:
        raise NotFound("Message not found.")

    message.hidden_at = None
    message.hidden_by_id = None
    message.hidden_reason = ""
    db.commit()

    audit_service.record(
        db,
        staff,
        AuditAction.RESTORE_MESSAGE,
        target_type="message",
        target_id=message.id,
        summary=f"Restored a message in {message.escrow.reference}",
        request=request,
    )
    manager.broadcast_sync(
        message.escrow_id,
        {"type": "moderation", "message_id": str(message.id), "hidden": False},
    )
    return _moderated(db, message)


def _moderated(db: DbSession, message: ChatMessage) -> ModeratedMessageRead:
    items, _total, _pages = admin_service.list_messages(
        db, escrow_id=message.escrow_id, page=1, page_size=100
    )
    found = next((item for item in items if item.id == message.id), None)
    if found is None:  # pragma: no cover - defensive
        raise NotFound("Message not found.")
    return found


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------


@router.get("/audit", response_model=Page[AuditLogRead], summary="Staff audit trail")
def list_audit(
    db: DbSession,
    staff: StaffUser,
    action: AuditAction | None = None,
    q: str = Query("", max_length=200),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> Page[AuditLogRead]:
    rows, total = audit_service.query(
        db, action=action, search=q, page=page, page_size=page_size
    )
    pages = max(1, -(-total // page_size))
    return Page[AuditLogRead](
        items=[AuditLogRead.from_entry(entry) for entry in rows],
        total=total,
        page=min(page, pages),
        page_size=page_size,
        pages=pages,
    )


def _broadcast(escrow, notice) -> None:
    from app.models.enums import STATUS_LABELS

    manager.broadcast_sync(
        escrow.id,
        {
            "type": "status",
            "status": escrow.status.value,
            "status_label": STATUS_LABELS[escrow.status],
            "message": MessageRead.from_message(notice).model_dump(mode="json"),
        },
    )
