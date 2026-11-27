"""Escrow request/response schemas."""

import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from app.core.sanitize import clean_line, clean_text

from app.models.enums import (
    CURRENCY_LABELS,
    EXPIRATION_CHOICES,
    RELEASE_STAGE_LABELS,
    ROLE_LABELS,
    STATUS_LABELS,
    TRANSACTION_KIND_LABELS,
    TRANSACTION_STATUS_LABELS,
    Currency,
    EscrowStatus,
    InviteStatus,
    MemberRole,
    ReleaseStage,
    TransactionKind,
    TransactionStatus,
)

MAX_AMOUNT = Decimal("1000000000")  # sanity ceiling, not a business limit
AMOUNT_SCALE = 8


class EscrowCreate(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=5000)
    # Accepted as a string so no float ever touches the amount.
    amount: Decimal
    currency: Currency
    expiration_days: int

    @field_validator("title")
    @classmethod
    def sanitize_title(cls, value: str) -> str:
        # Stripping markup can shorten the value, so the length check runs
        # against what will actually be stored, not what was submitted.
        value = clean_line(value)
        if len(value) < 3:
            raise ValueError("Title must be at least 3 characters.")
        return value

    @field_validator("description")
    @classmethod
    def sanitize_description(cls, value: str) -> str:
        return clean_text(value, allow_newlines=True)

    @field_validator("amount", mode="before")
    @classmethod
    def parse_amount(cls, value) -> Decimal:
        if isinstance(value, float):
            # Floats cannot represent most decimal amounts exactly.
            raise ValueError("Amount must be sent as a string or integer, not a float.")
        try:
            amount = Decimal(str(value).strip())
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("Amount must be a number.") from exc
        if not amount.is_finite():
            raise ValueError("Amount must be a number.")
        return amount

    @field_validator("amount")
    @classmethod
    def check_amount(cls, amount: Decimal) -> Decimal:
        if amount <= 0:
            raise ValueError("Amount must be greater than zero.")
        if amount > MAX_AMOUNT:
            raise ValueError("Amount is too large.")
        if -amount.as_tuple().exponent > AMOUNT_SCALE:
            raise ValueError(f"Amount supports at most {AMOUNT_SCALE} decimal places.")
        return amount

    @field_validator("expiration_days")
    @classmethod
    def check_expiration(cls, value: int) -> int:
        if value not in EXPIRATION_CHOICES:
            allowed = ", ".join(str(choice) for choice in EXPIRATION_CHOICES)
            raise ValueError(f"Expiration period must be one of: {allowed} days.")
        return value


class MemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role: MemberRole
    role_label: str = ""
    username: str = ""
    joined_at: datetime
    last_read_at: datetime | None = None

    @classmethod
    def from_member(cls, member) -> "MemberRead":
        return cls(
            role=member.role,
            role_label=ROLE_LABELS[member.role],
            username=member.user.display_username if member.user else "Unknown",
            joined_at=member.joined_at,
            last_read_at=member.last_read_at,
        )


class StatusEventRead(BaseModel):
    from_status: EscrowStatus | None
    to_status: EscrowStatus
    to_status_label: str
    changed_by: str | None
    note: str
    created_at: datetime

    @classmethod
    def from_event(cls, event) -> "StatusEventRead":
        return cls(
            from_status=event.from_status,
            to_status=event.to_status,
            to_status_label=STATUS_LABELS[event.to_status],
            changed_by=event.changed_by.display_username if event.changed_by else None,
            note=event.note,
            created_at=event.created_at,
        )


class EscrowSummary(BaseModel):
    """Row shape for the dashboard list."""

    id: uuid.UUID
    reference: str
    title: str
    amount: Decimal
    currency: Currency
    currency_label: str
    status: EscrowStatus
    status_label: str
    my_role: MemberRole
    my_role_label: str
    counterparty: str | None
    expires_at: datetime
    created_at: datetime
    released_amount: Decimal = Decimal("0")
    unread_count: int = 0

    @field_serializer("amount", "released_amount", when_used="json")
    def serialize_amount(self, value: Decimal) -> str:
        """Always emit the full fixed-point form, never scientific notation."""
        return format(value, "f")


class EscrowDetail(EscrowSummary):
    description: str
    expiration_days: int
    members: list[MemberRead]
    history: list[StatusEventRead]
    available_actions: list[str]
    invite_url: str | None = None
    invite_status: InviteStatus | None = None

    payment: "PaymentPlan"
    #: Buyer-only, and only while payment is actually due.
    instructions: "PaymentInstructions | None" = None
    transactions: "list[TransactionRead]" = []


class EscrowActionRequest(BaseModel):
    note: str = Field(default="", max_length=255)

    @field_validator("note")
    @classmethod
    def sanitize_note(cls, value: str) -> str:
        return clean_line(value)
    #: Optional on-chain hash the buyer can supply when declaring a payment.
    #: Never verified here — it only makes the admin's manual check faster.
    tx_hash: str = Field(default="", max_length=160)


class PaymentPlan(BaseModel):
    """Every money figure the buyer's screen needs, computed server-side."""

    total: Decimal
    released: Decimal
    outstanding: Decimal
    first_half: Decimal
    final_half: Decimal

    @field_serializer("total", "released", "outstanding", "first_half", "final_half",
                      when_used="json")
    def serialize_amounts(self, value: Decimal) -> str:
        return format(value, "f")


class PaymentInstructions(BaseModel):
    """Where and how the buyer should send the funds."""

    currency: Currency
    currency_label: str
    network: str
    address: str
    memo: str
    extra_instructions: str
    #: False when staff have not configured a wallet for this currency yet.
    available: bool
    amount_due: Decimal
    #: False before a seller has joined — the address is shown but funds
    #: must not be sent yet.
    ready_to_pay: bool
    awaiting_confirmation: bool

    @field_serializer("amount_due", when_used="json")
    def serialize_amount_due(self, value: Decimal) -> str:
        return format(value, "f")


class TransactionRead(BaseModel):
    id: uuid.UUID
    reference: str
    escrow_id: uuid.UUID
    escrow_reference: str | None = None
    kind: TransactionKind
    kind_label: str
    stage: ReleaseStage
    stage_label: str
    status: TransactionStatus
    status_label: str
    amount: Decimal
    currency: Currency
    currency_label: str
    address: str
    tx_hash: str
    requested_by: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    review_note: str
    note: str
    created_at: datetime

    @field_serializer("amount", when_used="json")
    def serialize_amount(self, value: Decimal) -> str:
        return format(value, "f")

    @classmethod
    def from_transaction(cls, transaction) -> "TransactionRead":
        return cls(
            id=transaction.id,
            reference=transaction.reference,
            escrow_id=transaction.escrow_id,
            escrow_reference=transaction.escrow.reference if transaction.escrow else None,
            kind=transaction.kind,
            kind_label=TRANSACTION_KIND_LABELS[transaction.kind],
            stage=transaction.stage,
            stage_label=RELEASE_STAGE_LABELS[transaction.stage],
            status=transaction.status,
            status_label=TRANSACTION_STATUS_LABELS[transaction.status],
            amount=transaction.amount,
            currency=transaction.currency,
            currency_label=CURRENCY_LABELS[transaction.currency],
            address=transaction.address,
            tx_hash=transaction.tx_hash,
            requested_by=(
                transaction.requested_by.display_username if transaction.requested_by else None
            ),
            reviewed_by=(
                transaction.reviewed_by.display_username if transaction.reviewed_by else None
            ),
            reviewed_at=transaction.reviewed_at,
            review_note=transaction.review_note,
            note=transaction.note,
            created_at=transaction.created_at,
        )


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class InvitePreview(BaseModel):
    """What an invited user sees before deciding."""

    escrow_id: uuid.UUID
    reference: str
    title: str
    description: str
    amount: Decimal
    currency: Currency
    currency_label: str
    status: EscrowStatus
    status_label: str
    buyer: str
    expires_at: datetime
    invite_expires_at: datetime
    invite_status: InviteStatus
    can_accept: bool
    blocked_reason: str | None = None
    already_member: bool = False

    @field_serializer("amount", when_used="json")
    def serialize_amount(self, value: Decimal) -> str:
        return format(value, "f")


class InviteLink(BaseModel):
    token: str
    url: str
    status: InviteStatus
    expires_at: datetime


def currency_label(currency: Currency) -> str:
    return CURRENCY_LABELS[currency]


def status_label(status: EscrowStatus) -> str:
    return STATUS_LABELS[status]

EscrowDetail.model_rebuild()
