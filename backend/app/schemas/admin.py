"""Admin request/response schemas."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.models.enums import (
    AUDIT_ACTION_LABELS,
    CURRENCY_LABELS,
    AuditAction,
    Currency,
    EscrowStatus,
    MessageKind,
)


class WalletRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    currency: Currency
    currency_label: str
    address: str
    memo: str
    network: str
    instructions: str
    is_active: bool
    updated_by: str | None
    updated_at: datetime

    @classmethod
    def from_wallet(cls, wallet) -> "WalletRead":
        return cls(
            currency=wallet.currency,
            currency_label=CURRENCY_LABELS[wallet.currency],
            address=wallet.address,
            memo=wallet.memo,
            network=wallet.network,
            instructions=wallet.instructions,
            is_active=wallet.is_active,
            updated_by=wallet.updated_by.display_username if wallet.updated_by else None,
            updated_at=wallet.updated_at,
        )


class WalletUpdate(BaseModel):
    address: str = Field(default="", max_length=255)
    memo: str = Field(default="", max_length=120)
    network: str = Field(default="", max_length=64)
    instructions: str = Field(default="", max_length=2000)
    is_active: bool = False


class TransactionReview(BaseModel):
    """Payload for confirming or rejecting a declared movement of money."""

    note: str = Field(default="", max_length=500)
    tx_hash: str = Field(default="", max_length=160)
    #: For releases: the seller address the payout was actually sent to.
    address: str = Field(default="", max_length=255)


class RejectionRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class AdminUserRead(BaseModel):
    id: int
    username: str
    email: str
    is_active: bool
    is_staff: bool
    suspended_reason: str
    created_at: datetime
    last_login_at: datetime | None
    escrow_count: int = 0

    @classmethod
    def from_user(cls, user, escrow_count: int = 0) -> "AdminUserRead":
        return cls(
            id=user.id,
            username=user.display_username,
            email=user.email,
            is_active=user.is_active,
            is_staff=user.is_staff,
            suspended_reason=user.suspended_reason,
            created_at=user.created_at,
            last_login_at=user.last_login_at,
            escrow_count=escrow_count,
        )


class AdminEscrowRead(BaseModel):
    id: uuid.UUID
    reference: str
    title: str
    amount: Decimal
    released_amount: Decimal
    currency: Currency
    currency_label: str
    status: EscrowStatus
    status_label: str
    buyer: str | None
    seller: str | None
    pending_transactions: int
    created_at: datetime
    expires_at: datetime

    @field_serializer("amount", "released_amount", when_used="json")
    def serialize_amounts(self, value: Decimal) -> str:
        return format(value, "f")


class ModeratedMessageRead(BaseModel):
    id: uuid.UUID
    escrow_id: uuid.UUID
    escrow_reference: str
    kind: MessageKind
    body: str
    sender: str | None
    sender_role_label: str | None
    is_hidden: bool
    hidden_reason: str
    hidden_by: str | None
    attachment_url: str | None
    created_at: datetime


class AuditLogRead(BaseModel):
    id: uuid.UUID
    actor: str | None
    action: AuditAction
    action_label: str
    target_type: str
    target_id: str
    summary: str
    ip_address: str
    created_at: datetime

    @classmethod
    def from_entry(cls, entry) -> "AuditLogRead":
        return cls(
            id=entry.id,
            actor=entry.actor.display_username if entry.actor else None,
            action=entry.action,
            action_label=AUDIT_ACTION_LABELS[entry.action],
            target_type=entry.target_type,
            target_id=entry.target_id,
            summary=entry.summary,
            ip_address=entry.ip_address,
            created_at=entry.created_at,
        )


class CurrencyVolume(BaseModel):
    currency: Currency
    currency_label: str
    held: Decimal
    released: Decimal
    escrow_count: int

    @field_serializer("held", "released", when_used="json")
    def serialize_amounts(self, value: Decimal) -> str:
        return format(value, "f")


class AdminStats(BaseModel):
    """The overview screen: what needs attention, and how the platform is doing."""

    users_total: int
    users_active_30d: int
    users_new_7d: int
    staff_total: int

    escrows_total: int
    escrows_open: int
    escrows_completed: int
    escrows_cancelled: int

    #: The work queue — these are the numbers staff act on.
    deposits_pending: int
    releases_pending: int

    messages_total: int
    messages_hidden: int

    volume: list[CurrencyVolume]
    status_breakdown: dict[str, int]


class NotificationRead(BaseModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str
    escrow_id: uuid.UUID | None
    read_at: datetime | None
    created_at: datetime

    @classmethod
    def from_notification(cls, notification) -> "NotificationRead":
        return cls(
            id=notification.id,
            kind=notification.kind.value,
            title=notification.title,
            body=notification.body,
            escrow_id=notification.escrow_id,
            read_at=notification.read_at,
            created_at=notification.created_at,
        )


class NotificationFeed(BaseModel):
    items: list[NotificationRead]
    unread: int
