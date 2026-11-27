"""Payment records and the platform's receiving wallets.

This build does not talk to any blockchain. Every movement of money is a
record created by a person and verified by a human administrator: the buyer
declares they have sent funds, an admin checks the chain themselves and
confirms. `EscrowTransaction` is that ledger.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.timeutils import utcnow
from app.database import Base
from app.models.enums import (
    Currency,
    ReleaseStage,
    TransactionKind,
    TransactionStatus,
)
from app.models.types import DecimalText


def _enum(python_enum, name: str):
    return SAEnum(
        python_enum,
        name=name,
        native_enum=False,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
        length=32,
    )


class PlatformWallet(Base):
    """A receiving address the platform publishes for a given currency.

    Addresses are placeholders in this build and are edited by staff in the
    admin settings screen rather than being derived from a wallet.
    """

    __tablename__ = "platform_wallets"

    currency: Mapped[Currency] = mapped_column(
        _enum(Currency, "wallet_currency"), primary_key=True
    )
    address: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    #: Some chains and exchanges require a memo/tag alongside the address.
    memo: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    network: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    #: Free-text guidance shown to the buyer under the address.
    instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)

    #: An unconfigured wallet must never be shown as if it were real.
    is_active: Mapped[bool] = mapped_column(default=False, nullable=False)

    updated_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    updated_by = relationship("User", lazy="joined")

    @property
    def is_usable(self) -> bool:
        return self.is_active and bool(self.address.strip())


class EscrowTransaction(Base):
    """One movement of money against an escrow, pending until an admin confirms."""

    __tablename__ = "escrow_transactions"
    __table_args__ = (
        Index("ix_transactions_status_created", "status", "created_at"),
        Index("ix_transactions_escrow_created", "escrow_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)

    #: Short human-quotable handle, e.g. "TX-4K7M2Q".
    reference: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)

    escrow_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("escrows.id", ondelete="CASCADE"), nullable=False, index=True
    )

    kind: Mapped[TransactionKind] = mapped_column(_enum(TransactionKind, "tx_kind"), nullable=False)
    stage: Mapped[ReleaseStage] = mapped_column(
        _enum(ReleaseStage, "tx_stage"), default=ReleaseStage.FULL, nullable=False
    )
    status: Mapped[TransactionStatus] = mapped_column(
        _enum(TransactionStatus, "tx_status"),
        default=TransactionStatus.PENDING,
        nullable=False,
        index=True,
    )

    amount: Mapped[Decimal] = mapped_column(DecimalText(scale=8), nullable=False)
    currency: Mapped[Currency] = mapped_column(_enum(Currency, "tx_currency"), nullable=False)

    #: Where the money went to, or came in to. Recorded for the audit trail.
    address: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    #: On-chain hash, typed in by whoever sent the funds. Never verified here.
    tx_hash: Mapped[str] = mapped_column(String(160), default="", nullable=False)

    #: Who declared this movement (buyer for deposits, buyer for releases).
    requested_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    #: The admin who verified it.
    reviewed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str] = mapped_column(String(500), default="", nullable=False)

    note: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    escrow = relationship("Escrow", back_populates="transactions")
    requested_by = relationship("User", foreign_keys=[requested_by_id], lazy="joined")
    reviewed_by = relationship("User", foreign_keys=[reviewed_by_id], lazy="joined")

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<EscrowTransaction {self.reference} {self.kind} {self.status}>"
