"""Staff audit trail.

Every state-changing admin action writes one row here. Rows are never updated
or deleted — a correction is a new entry — so the log can be trusted as an
account of what staff actually did.
"""

import uuid

from fastapi import Request
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.sanitize import clean_line
from app.models import AuditLog, User
from app.models.enums import AuditAction


def _request_meta(request: Request | None) -> tuple[str, str]:
    if request is None:
        return "", ""
    user_agent = (request.headers.get("user-agent") or "")[:255]
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()[:64], user_agent
    host = request.client.host if request.client else ""
    return host[:64], user_agent


def record(
    db: Session,
    actor: User | None,
    action: AuditAction,
    *,
    target_type: str = "",
    target_id: str | uuid.UUID = "",
    summary: str = "",
    request: Request | None = None,
    commit: bool = True,
) -> AuditLog:
    ip_address, user_agent = _request_meta(request)
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        action=action,
        target_type=target_type[:32],
        target_id=str(target_id)[:64],
        summary=clean_line(summary)[:500],
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry


def query(
    db: Session,
    *,
    action: AuditAction | None = None,
    actor_id: int | None = None,
    target_id: str = "",
    search: str = "",
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[AuditLog], int]:
    conditions = []
    if action is not None:
        conditions.append(AuditLog.action == action)
    if actor_id is not None:
        conditions.append(AuditLog.actor_id == actor_id)
    if target_id:
        conditions.append(AuditLog.target_id == target_id)
    if search:
        conditions.append(AuditLog.summary.ilike(f"%{search.strip()}%"))

    base: Select = select(AuditLog)
    if conditions:
        base = base.where(*conditions)

    total = db.scalar(
        select(func.count(AuditLog.id)).where(*conditions) if conditions
        else select(func.count(AuditLog.id))
    ) or 0

    rows = list(
        db.scalars(
            base.order_by(AuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return rows, total
