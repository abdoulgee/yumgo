"""In-app notifications."""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.sanitize import clean_line, clean_text
from app.core.timeutils import utcnow
from app.models import Escrow, EscrowMember, Notification
from app.models.enums import MemberRole, NotificationKind


def notify(
    db: Session,
    user_id: int,
    *,
    kind: NotificationKind,
    title: str,
    body: str = "",
    escrow_id: uuid.UUID | None = None,
    commit: bool = True,
) -> Notification:
    notification = Notification(
        user_id=user_id,
        escrow_id=escrow_id,
        kind=kind,
        title=clean_line(title)[:160],
        body=clean_text(body, allow_newlines=True)[:2000],
    )
    db.add(notification)
    if commit:
        db.commit()
        db.refresh(notification)
    return notification


def notify_escrow(
    db: Session,
    escrow: Escrow,
    *,
    kind: NotificationKind,
    title: str,
    body: str = "",
    exclude_user_id: int | None = None,
    roles: set[MemberRole] | None = None,
    commit: bool = True,
) -> list[Notification]:
    """Notify the escrow's members, optionally limited to certain roles.

    `exclude_user_id` skips whoever triggered the event — they already know.
    """
    created = []
    for member in escrow.members:
        if exclude_user_id is not None and member.user_id == exclude_user_id:
            continue
        if roles is not None and member.role not in roles:
            continue
        created.append(
            notify(
                db,
                member.user_id,
                kind=kind,
                title=title,
                body=body,
                escrow_id=escrow.id,
                commit=False,
            )
        )
    if commit and created:
        db.commit()
    return created


def notify_staff(
    db: Session,
    *,
    kind: NotificationKind,
    title: str,
    body: str = "",
    escrow_id: uuid.UUID | None = None,
    commit: bool = True,
) -> list[Notification]:
    """Tell every staff member something needs their attention."""
    from app.models import User

    staff_ids = db.scalars(
        select(User.id).where(User.is_staff.is_(True), User.is_active.is_(True))
    ).all()
    created = [
        notify(db, staff_id, kind=kind, title=title, body=body, escrow_id=escrow_id, commit=False)
        for staff_id in staff_ids
    ]
    if commit and created:
        db.commit()
    return created


def list_for_user(
    db: Session, user_id: int, *, limit: int = 20, unread_only: bool = False
) -> list[Notification]:
    query = select(Notification).where(Notification.user_id == user_id)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    return list(
        db.scalars(query.order_by(Notification.created_at.desc()).limit(limit)).all()
    )


def unread_count(db: Session, user_id: int) -> int:
    return db.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == user_id, Notification.read_at.is_(None)
        )
    ) or 0


def mark_all_read(db: Session, user_id: int) -> int:
    result = db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        .values(read_at=utcnow())
    )
    db.commit()
    return result.rowcount or 0


def mark_read(db: Session, user_id: int, notification_id: uuid.UUID) -> bool:
    notification = db.get(Notification, notification_id)
    # Scoped by user id so one person cannot mark another's notices read.
    if notification is None or notification.user_id != user_id:
        return False
    if notification.read_at is None:
        notification.read_at = utcnow()
        db.commit()
    return True
