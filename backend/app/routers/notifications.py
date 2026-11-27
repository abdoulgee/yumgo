"""In-app notification feed."""

import uuid

from fastapi import APIRouter, Query

from app.core.deps import CurrentUser, DbSession
from app.schemas.admin import NotificationFeed, NotificationRead
from app.services import notifications as notification_service
from app.services.errors import NotFound

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=NotificationFeed, summary="Your notifications")
def list_notifications(
    db: DbSession,
    current_user: CurrentUser,
    limit: int = Query(20, ge=1, le=100),
    unread_only: bool = False,
) -> NotificationFeed:
    items = notification_service.list_for_user(
        db, current_user.id, limit=limit, unread_only=unread_only
    )
    return NotificationFeed(
        items=[NotificationRead.from_notification(item) for item in items],
        unread=notification_service.unread_count(db, current_user.id),
    )


@router.post("/read", summary="Mark everything read")
def mark_all_read(db: DbSession, current_user: CurrentUser) -> dict[str, int]:
    return {"marked": notification_service.mark_all_read(db, current_user.id)}


@router.post("/{notification_id}/read", summary="Mark one notification read")
def mark_read(
    notification_id: uuid.UUID, db: DbSession, current_user: CurrentUser
) -> dict[str, bool]:
    if not notification_service.mark_read(db, current_user.id, notification_id):
        raise NotFound("Notification not found.")
    return {"ok": True}
