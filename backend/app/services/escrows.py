"""Escrow lifecycle: creation, status transitions, listing and expiry.

Every rule about who may do what, and which status may follow which, lives
here rather than in the routers — the WebSocket layer and the HTTP layer both
go through these functions.
"""

import logging
import math
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.core.security import hash_password, verify_password
from app.core.timeutils import as_utc, utcnow
from app.models import (
    ChatMessage,
    EscrowTransaction,
    Escrow,
    EscrowInvite,
    EscrowMember,
    EscrowStatusHistory,
    User,
)
from app.models.enums import (
    CLOSEABLE_STATUSES,
    CURRENCY_LABELS,
    FUNDED_STATUSES,
    NotificationKind,
    ReleaseStage,
    OPEN_STATUSES,
    ROLE_LABELS,
    STATUS_LABELS,
    TERMINAL_STATUSES,
    Currency,
    EscrowStatus,
    InviteStatus,
    MemberRole,
)
from app.schemas.escrow import (
    EscrowCreate,
    EscrowDetail,
    EscrowSummary,
    MemberRead,
    PaymentInstructions,
    PaymentPlan,
    StatusEventRead,
    TransactionRead,
)
from app.services import chat as chat_service
from app.services import notifications as notification_service
from app.services import payments as payment_service
from app.services.errors import Conflict, Forbidden, InvalidTransition, NotFound

# Unambiguous alphabet: no O/0, I/1, or similar look-alikes.
logger = logging.getLogger("yumgo.escrows")

REFERENCE_ALPHABET = "ACDEFGHJKLMNPQRTUVWXY34789"
REFERENCE_LENGTH = 6

#: Which statuses may follow which. Anything absent is rejected.
ALLOWED_TRANSITIONS: dict[EscrowStatus, frozenset[EscrowStatus]] = {
    EscrowStatus.PENDING_SELLER: frozenset(
        {EscrowStatus.WAITING_FUNDING, EscrowStatus.CANCELLED, EscrowStatus.EXPIRED}
    ),
    EscrowStatus.WAITING_FUNDING: frozenset(
        {EscrowStatus.AWAITING_CONFIRMATION, EscrowStatus.CANCELLED, EscrowStatus.EXPIRED}
    ),
    EscrowStatus.AWAITING_CONFIRMATION: frozenset(
        {
            EscrowStatus.ACTIVE,
            # An admin who cannot find the payment sends it back for another try.
            EscrowStatus.WAITING_FUNDING,
            EscrowStatus.CANCELLED,
            EscrowStatus.EXPIRED,
        }
    ),
    # Once funded the escrow holds real money, so it can no longer lapse on a
    # timer — only a person can end it.
    EscrowStatus.ACTIVE: frozenset(
        {EscrowStatus.PARTIALLY_RELEASED, EscrowStatus.COMPLETED, EscrowStatus.CANCELLED}
    ),
    EscrowStatus.PARTIALLY_RELEASED: frozenset(
        {EscrowStatus.COMPLETED, EscrowStatus.CANCELLED, EscrowStatus.CLOSED}
    ),
    # A completed escrow is finished but not filed away; an admin can still
    # close it. Everything else here is genuinely final.
    EscrowStatus.COMPLETED: frozenset({EscrowStatus.CLOSED}),
    EscrowStatus.CLOSED: frozenset(),
    EscrowStatus.CANCELLED: frozenset(),
    EscrowStatus.EXPIRED: frozenset(),
}

# Closing is an admin escape hatch available from any live status.
for _status in (
    EscrowStatus.PENDING_SELLER,
    EscrowStatus.WAITING_FUNDING,
    EscrowStatus.AWAITING_CONFIRMATION,
    EscrowStatus.ACTIVE,
):
    ALLOWED_TRANSITIONS[_status] = ALLOWED_TRANSITIONS[_status] | {EscrowStatus.CLOSED}

#: Tab name on the dashboard -> the statuses it covers.
TAB_FILTERS: dict[str, frozenset[EscrowStatus]] = {
    "all": frozenset(EscrowStatus),
    "pending": OPEN_STATUSES,
    "completed": frozenset({EscrowStatus.COMPLETED}),
    "cancelled": frozenset(
        {EscrowStatus.CANCELLED, EscrowStatus.CLOSED, EscrowStatus.EXPIRED}
    ),
}


# ---------------------------------------------------------------------------
# System admin account
# ---------------------------------------------------------------------------


def ensure_admin_user(db: Session) -> User:
    """Fetch, create or repair the platform's Escrow Admin account.

    This account is both the neutral third party seated in every escrow *and*
    the platform's own administrator login, so it is created with staff
    privileges. `ESCROW_ADMIN_PASSWORD` is applied on every boot rather than
    only at creation — otherwise changing the password in configuration would
    silently do nothing to an account that already exists, which is exactly
    the trap that makes people think the admin login is broken.
    """
    username = settings.escrow_admin_username.lower()
    admin = db.scalar(select(User).where(User.username == username))
    configured_password = settings.escrow_admin_password.strip()

    if admin is None:
        if configured_password:
            hashed = hash_password(configured_password)
        else:
            # Unusable password: the account exists so it can hold a seat in
            # escrows, but nobody can log in as it until one is configured.
            hashed = hash_password(secrets.token_urlsafe(48))
            logger.warning(
                "Escrow admin account created without a password. Set "
                "ESCROW_ADMIN_PASSWORD, or run: python -m app.cli seed-admin"
            )

        admin = User(
            username=username,
            display_username=settings.escrow_admin_username,
            email=settings.escrow_admin_email.lower(),
            hashed_password=hashed,
            is_staff=True,
        )
        db.add(admin)
        db.commit()
        db.refresh(admin)
        return admin

    changed = False

    # Self-healing: an account created by an older build has no staff flag,
    # which is what leaves an "admin" able to see everything and do nothing.
    if not admin.is_staff:
        admin.is_staff = True
        changed = True
        logger.info("Granted staff access to the escrow admin account.")

    # Re-apply the configured password so a configuration change actually
    # takes effect. Skipped when it already matches, to avoid rehashing on
    # every boot.
    if configured_password and not verify_password(configured_password, admin.hashed_password):
        admin.hashed_password = hash_password(configured_password)
        changed = True
        logger.info("Updated the escrow admin password from configuration.")

    # An admin locked out of their own platform has no route back in.
    if not admin.is_active:
        admin.is_active = True
        admin.suspended_at = None
        admin.suspended_reason = ""
        changed = True

    if changed:
        db.commit()
        db.refresh(admin)
    return admin


# ---------------------------------------------------------------------------
# Creation
# ---------------------------------------------------------------------------


def generate_reference(db: Session) -> str:
    """A short, unique, human-quotable handle such as `YG-7QK3P2`."""
    for _ in range(10):
        body = "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(REFERENCE_LENGTH))
        reference = f"YG-{body}"
        if db.scalar(select(Escrow.id).where(Escrow.reference == reference)) is None:
            return reference
    raise Conflict("Could not allocate an escrow reference. Please try again.")


def generate_invite_token() -> str:
    """32 random bytes — the invite link is a bearer secret."""
    return secrets.token_urlsafe(32)


def invite_url(token: str) -> str:
    return f"{settings.frontend_url.rstrip('/')}/invite/{token}"


def create_escrow(db: Session, creator: User, payload: EscrowCreate) -> Escrow:
    """Create an escrow with the creator as Buyer and the system as Admin."""
    now = utcnow()
    expires_at = now + timedelta(days=payload.expiration_days)

    escrow = Escrow(
        reference=generate_reference(db),
        title=payload.title,
        description=payload.description,
        amount=payload.amount,
        currency=payload.currency,
        status=EscrowStatus.PENDING_SELLER,
        expiration_days=payload.expiration_days,
        expires_at=expires_at,
        created_by_id=creator.id,
        created_at=now,
    )
    db.add(escrow)
    db.flush()  # assign escrow.id before the dependent rows

    # The creator is always the buyer.
    buyer_member = EscrowMember(escrow_id=escrow.id, user_id=creator.id, role=MemberRole.BUYER)
    db.add(buyer_member)

    # Every escrow gets the neutral third party.
    admin = ensure_admin_user(db)
    db.add(EscrowMember(escrow_id=escrow.id, user_id=admin.id, role=MemberRole.ADMIN))

    # The invitation link never outlives the escrow itself.
    invite_expiry = min(now + timedelta(hours=settings.invite_expire_hours), expires_at)
    db.add(
        EscrowInvite(
            escrow_id=escrow.id,
            token=generate_invite_token(),
            role=MemberRole.SELLER,
            expires_at=invite_expiry,
            created_by_id=creator.id,
        )
    )

    db.add(
        EscrowStatusHistory(
            escrow_id=escrow.id,
            from_status=None,
            to_status=EscrowStatus.PENDING_SELLER,
            changed_by_id=creator.id,
            note="Escrow created.",
        )
    )

    chat_service.post_system(
        db,
        escrow.id,
        f"Escrow {escrow.reference} created by {creator.display_username} (Buyer). "
        "Waiting for the seller to join.",
        commit=False,
    )
    # Flush so the notice's `created_at` default is evaluated before the read
    # marker is set — otherwise the buyer sees an unread badge on an escrow
    # they just created themselves.
    db.flush()
    buyer_member.last_read_at = utcnow()

    db.commit()
    db.refresh(escrow)
    return escrow


# ---------------------------------------------------------------------------
# Lookup and access control
# ---------------------------------------------------------------------------


def _detail_query() -> Select:
    return select(Escrow).options(
        selectinload(Escrow.members).joinedload(EscrowMember.user),
        selectinload(Escrow.history).joinedload(EscrowStatusHistory.changed_by),
        selectinload(Escrow.invites),
        selectinload(Escrow.transactions),
    )


def get_escrow(db: Session, escrow_id: uuid.UUID) -> Escrow:
    escrow = db.scalar(_detail_query().where(Escrow.id == escrow_id))
    if escrow is None:
        raise NotFound("Escrow not found.")
    return escrow


def get_member_or_403(escrow: Escrow, user: User) -> EscrowMember:
    """Membership is the only way in — non-members get a 404-equivalent 403."""
    member = escrow.member_for(user.id)
    if member is None:
        raise Forbidden("You are not a member of this escrow.")
    return member


def get_escrow_for_user(db: Session, escrow_id: uuid.UUID, user: User) -> tuple[Escrow, EscrowMember]:
    escrow = get_escrow(db, escrow_id)
    escrow = refresh_expiry(db, escrow)
    return escrow, get_member_or_403(escrow, user)


# ---------------------------------------------------------------------------
# Status transitions
# ---------------------------------------------------------------------------


def change_status(
    db: Session,
    escrow: Escrow,
    to_status: EscrowStatus,
    actor: User | None,
    note: str = "",
    commit: bool = True,
) -> Escrow:
    """Move an escrow to a new status, recording the change in history."""
    from_status = escrow.status

    if to_status == from_status:
        raise InvalidTransition(f"Escrow is already {STATUS_LABELS[to_status]}.")
    # The transition table is the only authority on what may follow what. An
    # empty set means genuinely final; Completed is not, because it can still
    # be closed.
    if not ALLOWED_TRANSITIONS[from_status]:
        raise InvalidTransition(
            f"This escrow is {STATUS_LABELS[from_status]} and can no longer change."
        )
    if to_status not in ALLOWED_TRANSITIONS[from_status]:
        raise InvalidTransition(
            f"Cannot move from {STATUS_LABELS[from_status]} to {STATUS_LABELS[to_status]}."
        )

    escrow.status = to_status
    escrow.updated_at = utcnow()
    db.add(
        EscrowStatusHistory(
            escrow_id=escrow.id,
            from_status=from_status,
            to_status=to_status,
            changed_by_id=actor.id if actor else None,
            note=note[:255],
        )
    )
    if commit:
        db.commit()
        db.refresh(escrow)
    return escrow


def available_actions(escrow: Escrow, role: MemberRole) -> list[str]:
    """Which actions this member may take on this escrow, right now."""
    is_buyer = role == MemberRole.BUYER
    is_admin = role == MemberRole.ADMIN

    # The admin branch runs before the terminal check on purpose: a Completed
    # escrow is finished for the trading parties but can still be closed.

    # The platform holds the funds and makes every payout, so releasing and
    # ending an escrow are administrator actions. The buyer's only lever is
    # deciding to pay in; after that they raise a dispute in the chat rather
    # than moving money themselves.
    if is_admin:
        actions: list[str] = []
        if escrow.status == EscrowStatus.ACTIVE:
            actions.append("release_first")
        if escrow.status == EscrowStatus.PARTIALLY_RELEASED:
            actions.append("release_final")
        # Available from every status, including Completed, so a finished
        # escrow can still be formally closed.
        if escrow.status not in CLOSEABLE_STATUSES:
            actions.append("close")
        return actions

    if escrow.status in TERMINAL_STATUSES:
        return []

    actions = []
    if escrow.status == EscrowStatus.PENDING_SELLER and is_buyer:
        actions.append("invite")

    # Only the buyer declares payment: it is their money and their claim, and
    # nobody else is in a position to know they sent it.
    if escrow.status == EscrowStatus.WAITING_FUNDING and is_buyer:
        actions.append("declare_payment")

    return actions


#: Action name -> the status it moves the escrow to.
ACTION_TARGETS: dict[str, EscrowStatus] = {
    "declare_payment": EscrowStatus.AWAITING_CONFIRMATION,
    "release_first": EscrowStatus.PARTIALLY_RELEASED,
    "release_final": EscrowStatus.COMPLETED,
    "close": EscrowStatus.CLOSED,
}

ACTION_NOTES: dict[str, str] = {
    "declare_payment": "Buyer declared the full payment was sent.",
    "release_first": "Escrow Admin paid the first 50% to the seller.",
    "release_final": "Escrow Admin paid the final 50% to the seller.",
    "close": "Escrow closed by an Escrow Admin.",
}


def perform_action(
    db: Session,
    escrow: Escrow,
    member: EscrowMember,
    action: str,
    note: str = "",
    *,
    tx_hash: str = "",
) -> tuple[Escrow, ChatMessage, EscrowTransaction | None]:
    """Run a lifecycle action, writing the ledger entry and notices it implies.

    Returns the updated escrow, the chat notice and any transaction created,
    so the caller can broadcast and audit without re-deriving them.
    """
    if action not in ACTION_TARGETS:
        raise InvalidTransition(f"Unknown action '{action}'.")
    if action not in available_actions(escrow, member.role):
        raise Forbidden(
            f"You cannot {action.replace('_', ' ')} this escrow as "
            f"{ROLE_LABELS[member.role]} while it is {STATUS_LABELS[escrow.status]}."
        )

    actor = member.user
    transaction: EscrowTransaction | None = None

    # The ledger entry is created before the status moves, so a rejected
    # payment (for example an unconfigured wallet) leaves the escrow untouched.
    if action == "declare_payment":
        transaction = payment_service.declare_deposit(
            db, escrow, actor, tx_hash=tx_hash, note=note
        )
    elif action == "release_first":
        transaction = payment_service.record_release(
            db, escrow, actor, ReleaseStage.FIRST_HALF, note=note
        )
    elif action == "release_final":
        transaction = payment_service.record_release(
            db, escrow, actor, ReleaseStage.FINAL_HALF, note=note
        )

    default_note = ACTION_NOTES[action]
    full_note = f"{default_note} {note}".strip() if note else default_note

    escrow = change_status(db, escrow, ACTION_TARGETS[action], actor, full_note, commit=False)

    notice = chat_service.post_system(
        db, escrow.id, _action_announcement(escrow, member, action, transaction), commit=False
    )
    _notify_action(db, escrow, member, action, transaction)

    # Flush so the notice has a timestamp, then advance the actor's own read
    # marker: they caused this notice, so it is not news to them.
    db.flush()
    member.last_read_at = utcnow()

    db.commit()
    db.refresh(escrow)
    db.refresh(notice)
    if transaction is not None:
        db.refresh(transaction)
    return escrow, notice, transaction


def _action_announcement(
    escrow: Escrow, member: EscrowMember, action: str, transaction: EscrowTransaction | None
) -> str:
    """The system message posted into the chat for an action."""
    who = f"{member.user.display_username} ({ROLE_LABELS[member.role]})"
    currency = CURRENCY_LABELS[escrow.currency]

    if action == "declare_payment":
        return (
            f"{who} reported sending the full {format(escrow.amount, 'f')} {currency}. "
            "An Escrow Admin will confirm the deposit before the escrow goes active."
        )
    if action in {"release_first", "release_final"}:
        amount = format(transaction.amount, "f") if transaction else ""
        remaining = format(payment_service.outstanding(escrow), "f")
        stage = "first 50%" if action == "release_first" else "final 50%"
        tail = (
            "The full amount has now been paid out and this escrow is complete."
            if action == "release_final"
            else f"{remaining} {currency} remains held in escrow."
        )
        return f"{who} paid the {stage} ({amount} {currency}) to the seller. {tail}"
    if action == "close":
        return f"{who} closed this escrow. No further action is possible."
    return f"{who} moved this escrow to {STATUS_LABELS[escrow.status]}."


def _notify_action(
    db: Session,
    escrow: Escrow,
    member: EscrowMember,
    action: str,
    transaction: EscrowTransaction | None,
) -> None:
    """Tell the people who need to act next."""
    currency = CURRENCY_LABELS[escrow.currency]

    if action == "declare_payment":
        notification_service.notify_staff(
            db,
            kind=NotificationKind.PAYMENT,
            title=f"Deposit to confirm — {escrow.reference}",
            body=(
                f"{member.user.display_username} reported sending "
                f"{format(escrow.amount, 'f')} {currency}. Verify it on-chain, then "
                "confirm or reject the deposit."
            ),
            escrow_id=escrow.id,
            commit=False,
        )
        notification_service.notify_escrow(
            db,
            escrow,
            kind=NotificationKind.PAYMENT,
            title=f"Payment reported — {escrow.reference}",
            body="The buyer has reported sending the funds. Waiting for an Escrow "
            "Admin to confirm the deposit.",
            exclude_user_id=member.user_id,
            roles={MemberRole.SELLER},
            commit=False,
        )
        return

    if action in {"release_first", "release_final"}:
        amount = format(transaction.amount, "f") if transaction else ""
        remaining = format(payment_service.outstanding(escrow), "f")
        stage = "first 50%" if action == "release_first" else "final 50%"
        # Both trading parties need to know money moved: the seller to expect
        # it, the buyer because it is their deposit being paid out.
        notification_service.notify_escrow(
            db,
            escrow,
            kind=NotificationKind.PAYMENT,
            title=f"{escrow.reference}: {stage} paid to the seller",
            body=(
                f"An Escrow Admin paid {amount} {currency} to the seller. "
                + (
                    "The escrow is now complete."
                    if action == "release_final"
                    else f"{remaining} {currency} remains held in escrow."
                )
            ),
            exclude_user_id=member.user_id,
            commit=False,
        )
        return

    notification_service.notify_escrow(
        db,
        escrow,
        kind=NotificationKind.ESCROW_STATUS,
        title=f"{escrow.reference} is now {STATUS_LABELS[escrow.status]}",
        body=f"{member.user.display_username} updated escrow {escrow.reference}.",
        exclude_user_id=member.user_id,
        commit=False,
    )


# ---------------------------------------------------------------------------
# Expiry
# ---------------------------------------------------------------------------


def refresh_expiry(db: Session, escrow: Escrow) -> Escrow:
    """Expire this escrow if its deadline has passed (checked on read)."""
    if escrow.status in TERMINAL_STATUSES:
        return escrow
    # A funded escrow holds real money. Letting a timer close it would strand
    # the buyer's deposit with no route to a refund, so once the platform is
    # custodian the deadline stops applying and a human has to resolve it.
    if escrow.status in FUNDED_STATUSES:
        return escrow
    if as_utc(escrow.expires_at) > utcnow():
        return escrow
    return change_status(
        db, escrow, EscrowStatus.EXPIRED, None, "Expiration period elapsed."
    )


def expire_due_escrows(db: Session) -> int:
    """Sweep every overdue escrow. Returns how many were expired."""
    expirable = OPEN_STATUSES - FUNDED_STATUSES
    due = db.scalars(
        select(Escrow).where(
            Escrow.status.in_(list(expirable)),
            Escrow.expires_at <= utcnow(),
        )
    ).all()

    for escrow in due:
        change_status(
            db, escrow, EscrowStatus.EXPIRED, None, "Expiration period elapsed.", commit=False
        )
    if due:
        db.commit()
    return len(due)


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------


def _unread_counts(db: Session, user_id: int, escrow_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Unread message counts for a page of escrows, in one query."""
    if not escrow_ids:
        return {}

    rows = db.execute(
        select(ChatMessage.escrow_id, func.count(ChatMessage.id))
        .join(
            EscrowMember,
            and_(
                EscrowMember.escrow_id == ChatMessage.escrow_id,
                EscrowMember.user_id == user_id,
            ),
        )
        .where(
            ChatMessage.escrow_id.in_(escrow_ids),
            or_(ChatMessage.sender_id.is_(None), ChatMessage.sender_id != user_id),
            or_(
                EscrowMember.last_read_at.is_(None),
                ChatMessage.created_at > EscrowMember.last_read_at,
            ),
        )
        .group_by(ChatMessage.escrow_id)
    ).all()
    return {escrow_id: count for escrow_id, count in rows}


def list_escrows(
    db: Session,
    user: User,
    *,
    tab: str = "all",
    status: EscrowStatus | None = None,
    currency: Currency | None = None,
    role: MemberRole | None = None,
    query: str = "",
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EscrowSummary], int, int]:
    """Return `(rows, total, pages)` for the dashboard list."""
    # Statuses are stale until the sweep runs, so bring them current first.
    expire_due_escrows(db)

    membership = select(EscrowMember.escrow_id).where(EscrowMember.user_id == user.id)
    conditions = [Escrow.id.in_(membership)]

    tab_statuses = TAB_FILTERS.get(tab, TAB_FILTERS["all"])
    if tab_statuses != TAB_FILTERS["all"]:
        conditions.append(Escrow.status.in_(list(tab_statuses)))

    if status is not None:
        conditions.append(Escrow.status == status)
    if currency is not None:
        conditions.append(Escrow.currency == currency)

    if role is not None:
        role_match = select(EscrowMember.escrow_id).where(
            EscrowMember.user_id == user.id, EscrowMember.role == role
        )
        conditions.append(Escrow.id.in_(role_match))

    term = query.strip()
    if term:
        like = f"%{term}%"
        conditions.append(
            or_(
                Escrow.title.ilike(like),
                Escrow.description.ilike(like),
                Escrow.reference.ilike(like),
            )
        )

    total = db.scalar(select(func.count(Escrow.id)).where(*conditions)) or 0
    pages = max(1, math.ceil(total / page_size))
    page = min(max(page, 1), pages)

    escrows = (
        db.scalars(
            _detail_query()
            .where(*conditions)
            .order_by(Escrow.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )

    unread = _unread_counts(db, user.id, [escrow.id for escrow in escrows])
    rows = [
        summarize(escrow, escrow.member_for(user.id), unread.get(escrow.id, 0)) for escrow in escrows
    ]
    return rows, total, pages


# ---------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------


def _counterparty(escrow: Escrow, member: EscrowMember) -> str | None:
    """The other trading party — the admin is not a counterparty."""
    wanted = MemberRole.SELLER if member.role == MemberRole.BUYER else MemberRole.BUYER
    other = escrow.member_with_role(wanted)
    return other.user.display_username if other and other.user else None


def summarize(escrow: Escrow, member: EscrowMember, unread: int = 0) -> EscrowSummary:
    return EscrowSummary(
        id=escrow.id,
        reference=escrow.reference,
        title=escrow.title,
        amount=escrow.amount,
        currency=escrow.currency,
        currency_label=CURRENCY_LABELS[escrow.currency],
        status=escrow.status,
        status_label=STATUS_LABELS[escrow.status],
        my_role=member.role,
        my_role_label=ROLE_LABELS[member.role],
        counterparty=_counterparty(escrow, member),
        expires_at=escrow.expires_at,
        created_at=escrow.created_at,
        released_amount=escrow.released_amount,
        unread_count=unread,
    )


def active_invite(escrow: Escrow) -> EscrowInvite | None:
    """The most recent invite that can still be used."""
    open_invites = [invite for invite in escrow.invites if invite.is_open]
    if not open_invites:
        return None
    return max(open_invites, key=lambda invite: invite.created_at)


def detail(
    escrow: Escrow, member: EscrowMember, unread: int = 0, db: Session | None = None
) -> EscrowDetail:
    summary = summarize(escrow, member, unread)

    # Only the buyer ever sees the invitation link.
    invite = active_invite(escrow)
    show_invite = member.role == MemberRole.BUYER and invite is not None

    ordered_members = sorted(
        escrow.members,
        key=lambda m: [MemberRole.BUYER, MemberRole.SELLER, MemberRole.ADMIN].index(m.role),
    )
    ordered_history = sorted(escrow.history, key=lambda event: event.created_at)

    # Every party sees the ledger — that transparency is the point of escrow.
    transactions = sorted(escrow.transactions, key=lambda tx: tx.created_at)

    instructions = None
    if db is not None:
        raw = payment_service.payment_instructions(db, escrow, member.role)
        if raw is not None:
            instructions = PaymentInstructions(**raw)

    return EscrowDetail(
        **summary.model_dump(),
        description=escrow.description,
        expiration_days=escrow.expiration_days,
        members=[MemberRead.from_member(m) for m in ordered_members],
        history=[StatusEventRead.from_event(event) for event in ordered_history],
        available_actions=available_actions(escrow, member.role),
        invite_url=invite_url(invite.token) if show_invite else None,
        invite_status=invite.status if invite else _last_invite_status(escrow),
        payment=PaymentPlan(**payment_service.payment_plan(escrow)),
        instructions=instructions,
        transactions=[TransactionRead.from_transaction(tx) for tx in transactions],
    )


def _last_invite_status(escrow: Escrow) -> InviteStatus | None:
    if not escrow.invites:
        return None
    return max(escrow.invites, key=lambda invite: invite.created_at).status
