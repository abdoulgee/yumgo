"""Staff audit trail, user notifications and refresh-token records."""

import uuid
from datetime import datetime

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
from app.models.enums import AuditAction, NotificationKind


def _enum(python_enum, name: str):
    return SAEnum(
        python_enum,
        name=name,
        native_enum=False,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
        length=32,
    )


class AuditLog(Base):
    """Append-only record of every staff action.

    Nothing here is ever updated or deleted; corrections are new rows. This is
    the record you would hand to an auditor asking who released what, when.
    """

    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_actor_created", "actor_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)

    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[AuditAction] = mapped_column(
        _enum(AuditAction, "audit_action"), nullable=False, index=True
    )

    #: What was acted on: "escrow", "transaction", "user", "message", "wallet".
    target_type: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), default="", nullable=False, index=True)

    summary: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    #: Request metadata, useful when reconstructing an incident.
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    user_agent: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    actor = relationship("User", lazy="joined")


class Notification(Base):
    """An in-app notice for one user."""

    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    escrow_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("escrows.id", ondelete="CASCADE"), nullable=True, index=True
    )

    kind: Mapped[NotificationKind] = mapped_column(
        _enum(NotificationKind, "notification_kind"),
        default=NotificationKind.SYSTEM,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)

    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    user = relationship("User")
    escrow = relationship("Escrow")


class RefreshToken(Base):
    """A rotating refresh token, stored only as a hash.

    The raw value goes to the browser in an HttpOnly cookie and is never
    persisted here — a database leak cannot be replayed into live sessions.
    Rotation on every use means a stolen token is detectable: if the same
    token is presented twice, the whole family is revoked.
    """

    __tablename__ = "refresh_tokens"
    __table_args__ = (Index("ix_refresh_user_expires", "user_id", "expires_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)

    #: Every token descended from one login shares a family id, so detecting a
    #: replay lets the whole session be revoked at once.
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: Set when this token is exchanged, so a second use is detectable.
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user_agent: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    user = relationship("User")
