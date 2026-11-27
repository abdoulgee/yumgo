"""Admin-side queries: statistics, user and escrow browsing, moderation.

The write paths (confirming payments, suspending users) live in the router so
that auditing and notification stay next to the decision that triggered them.
"""

import math
import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.timeutils import utcnow
from app.models import (
    ChatMessage,
    Escrow,
    EscrowMember,
    EscrowTransaction,
    User,
)
from app.models.enums import (
    CURRENCY_LABELS,
    OPEN_STATUSES,
    ROLE_LABELS,
    STATUS_LABELS,
    Currency,
    EscrowStatus,
    MemberRole,
    TransactionKind,
    TransactionStatus,
)
from app.schemas.admin import (
    AdminEscrowRead,
    AdminStats,
    AdminUserRead,
    CurrencyVolume,
    ModeratedMessageRead,
)


def paginate(total: int, page: int, page_size: int) -> tuple[int, int]:
    pages = max(1, math.ceil(total / page_size))
    return min(max(page, 1), pages), pages


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------


def statistics(db: Session) -> AdminStats:
    now = utcnow()

    users_total = db.scalar(select(func.count(User.id))) or 0
    staff_total = db.scalar(select(func.count(User.id)).where(User.is_staff.is_(True))) or 0
    users_active_30d = (
        db.scalar(
            select(func.count(User.id)).where(User.last_login_at >= now - timedelta(days=30))
        )
        or 0
    )
    users_new_7d = (
        db.scalar(select(func.count(User.id)).where(User.created_at >= now - timedelta(days=7)))
        or 0
    )

    status_rows = db.execute(
        select(Escrow.status, func.count(Escrow.id)).group_by(Escrow.status)
    ).all()
    status_breakdown = {STATUS_LABELS[status]: count for status, count in status_rows}
    by_status = {status: count for status, count in status_rows}

    escrows_total = sum(by_status.values())
    escrows_open = sum(by_status.get(status, 0) for status in OPEN_STATUSES)

    deposits_pending = (
        db.scalar(
            select(func.count(EscrowTransaction.id)).where(
                EscrowTransaction.kind == TransactionKind.DEPOSIT,
                EscrowTransaction.status == TransactionStatus.PENDING,
            )
        )
        or 0
    )
    releases_pending = (
        db.scalar(
            select(func.count(EscrowTransaction.id)).where(
                EscrowTransaction.kind == TransactionKind.RELEASE,
                EscrowTransaction.status == TransactionStatus.PENDING,
            )
        )
        or 0
    )

    messages_total = db.scalar(select(func.count(ChatMessage.id))) or 0
    messages_hidden = (
        db.scalar(select(func.count(ChatMessage.id)).where(ChatMessage.hidden_at.isnot(None)))
        or 0
    )

    return AdminStats(
        users_total=users_total,
        users_active_30d=users_active_30d,
        users_new_7d=users_new_7d,
        staff_total=staff_total,
        escrows_total=escrows_total,
        escrows_open=escrows_open,
        escrows_completed=by_status.get(EscrowStatus.COMPLETED, 0),
        escrows_cancelled=by_status.get(EscrowStatus.CANCELLED, 0)
        + by_status.get(EscrowStatus.EXPIRED, 0),
        deposits_pending=deposits_pending,
        releases_pending=releases_pending,
        messages_total=messages_total,
        messages_hidden=messages_hidden,
        volume=_volume_by_currency(db),
        status_breakdown=status_breakdown,
    )


def _volume_by_currency(db: Session) -> list[CurrencyVolume]:
    """How much is held and how much has been released, per currency.

    Amounts are stored as text (exact decimals), so they cannot be summed in
    SQL — the rows are added up in Python with `Decimal` instead. At this
    scale that is fine; a reporting table would be the answer if it were not.
    """
    escrows = db.scalars(
        select(Escrow).where(Escrow.status.in_(list(OPEN_STATUSES) + [EscrowStatus.COMPLETED]))
    ).all()

    totals: dict[Currency, dict] = {}
    for escrow in escrows:
        bucket = totals.setdefault(
            escrow.currency, {"held": Decimal("0"), "released": Decimal("0"), "count": 0}
        )
        bucket["count"] += 1
        bucket["released"] += escrow.released_amount
        if escrow.status in OPEN_STATUSES:
            bucket["held"] += escrow.amount - escrow.released_amount

    order = list(Currency)
    return [
        CurrencyVolume(
            currency=currency,
            currency_label=CURRENCY_LABELS[currency],
            held=values["held"],
            released=values["released"],
            escrow_count=values["count"],
        )
        for currency, values in sorted(totals.items(), key=lambda item: order.index(item[0]))
    ]


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


def list_users(
    db: Session,
    *,
    search: str = "",
    status_filter: str = "all",
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[AdminUserRead], int, int]:
    conditions = []
    term = search.strip()
    if term:
        like = f"%{term}%"
        conditions.append(or_(User.username.ilike(like), User.email.ilike(like)))
    if status_filter == "staff":
        conditions.append(User.is_staff.is_(True))
    elif status_filter == "suspended":
        conditions.append(User.is_active.is_(False))
    elif status_filter == "active":
        conditions.append(User.is_active.is_(True))

    count_query = select(func.count(User.id))
    query: Select = select(User)
    if conditions:
        count_query = count_query.where(*conditions)
        query = query.where(*conditions)

    total = db.scalar(count_query) or 0
    page, pages = paginate(total, page, page_size)

    users = db.scalars(
        query.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    counts = dict(
        db.execute(
            select(EscrowMember.user_id, func.count(EscrowMember.id))
            .where(EscrowMember.user_id.in_([user.id for user in users] or [0]))
            .group_by(EscrowMember.user_id)
        ).all()
    )
    rows = [AdminUserRead.from_user(user, counts.get(user.id, 0)) for user in users]
    return rows, total, pages


# ---------------------------------------------------------------------------
# Escrows
# ---------------------------------------------------------------------------


def list_escrows(
    db: Session,
    *,
    search: str = "",
    status: EscrowStatus | None = None,
    currency: Currency | None = None,
    needs_action: bool = False,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[AdminEscrowRead], int, int]:
    conditions = []
    term = search.strip()
    if term:
        like = f"%{term}%"
        conditions.append(or_(Escrow.title.ilike(like), Escrow.reference.ilike(like)))
    if status is not None:
        conditions.append(Escrow.status == status)
    if currency is not None:
        conditions.append(Escrow.currency == currency)
    if needs_action:
        # Anything with money waiting on a human decision.
        pending = select(EscrowTransaction.escrow_id).where(
            EscrowTransaction.status == TransactionStatus.PENDING
        )
        conditions.append(Escrow.id.in_(pending))

    count_query = select(func.count(Escrow.id))
    query: Select = select(Escrow).options(
        selectinload(Escrow.members).joinedload(EscrowMember.user),
        selectinload(Escrow.transactions),
    )
    if conditions:
        count_query = count_query.where(*conditions)
        query = query.where(*conditions)

    total = db.scalar(count_query) or 0
    page, pages = paginate(total, page, page_size)

    escrows = (
        db.scalars(
            query.order_by(Escrow.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )

    rows = []
    for escrow in escrows:
        buyer = escrow.member_with_role(MemberRole.BUYER)
        seller = escrow.member_with_role(MemberRole.SELLER)
        rows.append(
            AdminEscrowRead(
                id=escrow.id,
                reference=escrow.reference,
                title=escrow.title,
                amount=escrow.amount,
                released_amount=escrow.released_amount,
                currency=escrow.currency,
                currency_label=CURRENCY_LABELS[escrow.currency],
                status=escrow.status,
                status_label=STATUS_LABELS[escrow.status],
                buyer=buyer.user.display_username if buyer and buyer.user else None,
                seller=seller.user.display_username if seller and seller.user else None,
                pending_transactions=sum(
                    1 for tx in escrow.transactions if tx.status == TransactionStatus.PENDING
                ),
                created_at=escrow.created_at,
                expires_at=escrow.expires_at,
            )
        )
    return rows, total, pages


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------


def list_transactions(
    db: Session,
    *,
    search: str = "",
    kind: TransactionKind | None = None,
    status: TransactionStatus | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[EscrowTransaction], int, int]:
    conditions = []
    term = search.strip()
    if term:
        like = f"%{term}%"
        conditions.append(
            or_(
                EscrowTransaction.reference.ilike(like),
                EscrowTransaction.tx_hash.ilike(like),
                EscrowTransaction.address.ilike(like),
            )
        )
    if kind is not None:
        conditions.append(EscrowTransaction.kind == kind)
    if status is not None:
        conditions.append(EscrowTransaction.status == status)

    count_query = select(func.count(EscrowTransaction.id))
    query: Select = select(EscrowTransaction).options(joinedload(EscrowTransaction.escrow))
    if conditions:
        count_query = count_query.where(*conditions)
        query = query.where(*conditions)

    total = db.scalar(count_query) or 0
    page, pages = paginate(total, page, page_size)

    rows = list(
        db.scalars(
            query.order_by(
                # Pending work first, newest within that.
                (EscrowTransaction.status != TransactionStatus.PENDING),
                EscrowTransaction.created_at.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return rows, total, pages


# ---------------------------------------------------------------------------
# Chat moderation
# ---------------------------------------------------------------------------


def list_messages(
    db: Session,
    *,
    search: str = "",
    escrow_id: uuid.UUID | None = None,
    hidden_only: bool = False,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[ModeratedMessageRead], int, int]:
    conditions = []
    term = search.strip()
    if term:
        conditions.append(ChatMessage.body.ilike(f"%{term}%"))
    if escrow_id is not None:
        conditions.append(ChatMessage.escrow_id == escrow_id)
    if hidden_only:
        conditions.append(ChatMessage.hidden_at.isnot(None))

    count_query = select(func.count(ChatMessage.id))
    query: Select = select(ChatMessage).options(
        joinedload(ChatMessage.escrow), joinedload(ChatMessage.sender)
    )
    if conditions:
        count_query = count_query.where(*conditions)
        query = query.where(*conditions)

    total = db.scalar(count_query) or 0
    page, pages = paginate(total, page, page_size)

    messages = (
        db.scalars(
            query.order_by(ChatMessage.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )

    rows = [
        ModeratedMessageRead(
            id=message.id,
            escrow_id=message.escrow_id,
            escrow_reference=message.escrow.reference if message.escrow else "",
            kind=message.kind,
            body=message.body,
            sender=message.sender.display_username if message.sender else None,
            sender_role_label=(
                ROLE_LABELS[message.sender_role] if message.sender_role else None
            ),
            is_hidden=message.is_hidden,
            hidden_reason=message.hidden_reason,
            hidden_by=message.hidden_by.display_username if message.hidden_by else None,
            attachment_url=(
                f"/api/escrows/{message.escrow_id}/messages/{message.id}/attachment"
                if message.attachment_path
                else None
            ),
            created_at=message.created_at,
        )
        for message in messages
    ]
    return rows, total, pages
