"""Escrow domain tables.

All escrow-side primary keys are UUIDs so identifiers can be handed out in
links and URLs without leaking row counts or being guessable.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.timeutils import as_utc, utcnow
from app.database import Base
from app.models.enums import (
    Currency,
    EscrowStatus,
    InviteStatus,
    MemberRole,
    MessageKind,
)
from app.models.types import DecimalText


def _enum(python_enum, name: str):
    """VARCHAR + CHECK constraint rather than a native DB enum.

    SQLite has no ENUM type, and this keeps adding a value to a migration-free
    change on every backend.
    """
    return SAEnum(
        python_enum,
        name=name,
        native_enum=False,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
        length=32,
    )


class Escrow(Base):
    __tablename__ = "escrows"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)

    # Short human-readable handle (e.g. "YG-7QK3P2"). UUIDs are unusable in a
    # support conversation; this is what gets quoted in the UI.
    reference: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)

    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")

    amount: Mapped[Decimal] = mapped_column(DecimalText(scale=8), nullable=False)
    currency: Mapped[Currency] = mapped_column(_enum(Currency, "currency"), nullable=False)

    status: Mapped[EscrowStatus] = mapped_column(
        _enum(EscrowStatus, "escrow_status"),
        default=EscrowStatus.PENDING_SELLER,
        nullable=False,
        index=True,
    )

    #: How much of `amount` has been released to the seller so far. Derived
    #: from confirmed release transactions but stored so listings and filters
    #: do not need to aggregate the ledger on every read.
    released_amount: Mapped[Decimal] = mapped_column(
        DecimalText(scale=8), default=Decimal("0"), nullable=False
    )
    #: Set when an admin confirms the buyer's deposit.
    funded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    expiration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

    created_by_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    created_by = relationship("User", foreign_keys=[created_by_id])
    members = relationship(
        "EscrowMember", back_populates="escrow", cascade="all, delete-orphan", lazy="selectin"
    )
    invites = relationship("EscrowInvite", back_populates="escrow", cascade="all, delete-orphan")
    history = relationship(
        "EscrowStatusHistory", back_populates="escrow", cascade="all, delete-orphan"
    )
    messages = relationship("ChatMessage", back_populates="escrow", cascade="all, delete-orphan")
    transactions = relationship(
        "EscrowTransaction", back_populates="escrow", cascade="all, delete-orphan"
    )

    def member_for(self, user_id: int) -> "EscrowMember | None":
        return next((m for m in self.members if m.user_id == user_id), None)

    def member_with_role(self, role: MemberRole) -> "EscrowMember | None":
        return next((m for m in self.members if m.role == role), None)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Escrow {self.reference} {self.status}>"


class EscrowMember(Base):
    """A user's seat in an escrow, with the role they hold."""

    __tablename__ = "escrow_members"
    __table_args__ = (
        # One seat per user, and one holder per role.
        UniqueConstraint("escrow_id", "user_id", name="uq_member_escrow_user"),
        UniqueConstraint("escrow_id", "role", name="uq_member_escrow_role"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    escrow_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("escrows.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[MemberRole] = mapped_column(_enum(MemberRole, "member_role"), nullable=False)

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    # Drives read receipts: everything created at or before this is "seen".
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    escrow = relationship("Escrow", back_populates="members")
    user = relationship("User", lazy="joined")


class EscrowInvite(Base):
    """A shareable invitation for the seller seat."""

    __tablename__ = "escrow_invites"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    escrow_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("escrows.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # 32 random bytes, URL-safe. Anyone holding it can claim the seller seat,
    # so it is treated as a secret and can be revoked and reissued.
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    role: Mapped[MemberRole] = mapped_column(
        _enum(MemberRole, "invite_role"), default=MemberRole.SELLER, nullable=False
    )

    status: Mapped[InviteStatus] = mapped_column(
        _enum(InviteStatus, "invite_status"), default=InviteStatus.PENDING, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    responded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    escrow = relationship("Escrow", back_populates="invites")

    @property
    def is_expired(self) -> bool:
        return as_utc(self.expires_at) <= utcnow()

    @property
    def is_open(self) -> bool:
        return self.status == InviteStatus.PENDING and not self.is_expired


class EscrowStatusHistory(Base):
    """Append-only audit trail of every status change."""

    __tablename__ = "escrow_status_history"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    escrow_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("escrows.id", ondelete="CASCADE"), nullable=False, index=True
    )

    from_status: Mapped[EscrowStatus | None] = mapped_column(
        _enum(EscrowStatus, "history_from_status"), nullable=True
    )
    to_status: Mapped[EscrowStatus] = mapped_column(
        _enum(EscrowStatus, "history_to_status"), nullable=False
    )

    # Null when the system made the change (for example an expiry sweep).
    changed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    escrow = relationship("Escrow", back_populates="history")
    changed_by = relationship("User", lazy="joined")


class ChatMessage(Base):
    """Escrow chat. Messages are kept permanently as part of the audit trail."""

    __tablename__ = "escrow_messages"
    __table_args__ = (
        # The chat is always read as "this room, newest first".
        Index("ix_messages_escrow_created", "escrow_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    escrow_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("escrows.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Null for system notices ("Seller joined the escrow").
    sender_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sender_role: Mapped[MemberRole | None] = mapped_column(
        _enum(MemberRole, "message_sender_role"), nullable=True
    )

    kind: Mapped[MessageKind] = mapped_column(
        _enum(MessageKind, "message_kind"), default=MessageKind.TEXT, nullable=False
    )
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Image attachments live on disk; only metadata is stored here.
    attachment_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attachment_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attachment_mime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attachment_size: Mapped[int | None] = mapped_column(Integer, nullable=True)

    #: Moderation. Hidden messages stay in the database — the transcript is
    #: evidence in a dispute — but their body is withheld from members.
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hidden_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    hidden_reason: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    escrow = relationship("Escrow", back_populates="messages")
    sender = relationship("User", foreign_keys=[sender_id], lazy="joined")
    hidden_by = relationship("User", foreign_keys=[hidden_by_id])

    @property
    def is_hidden(self) -> bool:
        return self.hidden_at is not None
