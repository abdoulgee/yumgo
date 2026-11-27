"""Session issuing, refresh-token rotation and revocation."""

import uuid
from datetime import timedelta

from fastapi import Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import (
    create_access_token,
    generate_csrf_token,
    generate_refresh_token,
    hash_refresh_token,
)
from app.core.timeutils import as_utc, utcnow
from app.models import RefreshToken, User
from app.services.errors import Unauthorized


def _client_meta(request: Request | None) -> tuple[str, str]:
    if request is None:
        return "", ""
    user_agent = (request.headers.get("user-agent") or "")[:255]
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()[:64], user_agent
    host = request.client.host if request.client else ""
    return host[:64], user_agent


def issue_session(
    db: Session,
    user: User,
    response: Response,
    request: Request | None = None,
    *,
    remember_me: bool = False,
    family_id: uuid.UUID | None = None,
) -> tuple[str, int]:
    """Mint an access token and set the refresh + CSRF cookies.

    Returns `(access_token, expires_in_seconds)`. The refresh token itself is
    never returned to JavaScript — it only exists in an HttpOnly cookie.
    """
    days = (
        settings.remember_me_refresh_expire_days
        if remember_me
        else settings.refresh_token_expire_days
    )
    raw_refresh = generate_refresh_token()
    ip_address, user_agent = _client_meta(request)

    record = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(raw_refresh),
        family_id=family_id or uuid.uuid4(),
        expires_at=utcnow() + timedelta(days=days),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.add(record)
    db.commit()

    _set_auth_cookies(response, raw_refresh, max_age=days * 86400)
    return create_access_token(user.id)


def _set_auth_cookies(response: Response, refresh_token: str, max_age: int) -> None:
    common = {
        "secure": settings.cookie_secure,
        "samesite": settings.cookie_samesite,
        "path": "/api/auth",
        "max_age": max_age,
    }
    if settings.cookie_domain:
        common["domain"] = settings.cookie_domain

    # HttpOnly: script cannot read it, so XSS cannot exfiltrate the session.
    response.set_cookie(settings.refresh_cookie_name, refresh_token, httponly=True, **common)

    # The CSRF token is deliberately readable by script — the client has to
    # echo it in a header, which a cross-site form post cannot do.
    response.set_cookie(settings.csrf_cookie_name, generate_csrf_token(), httponly=False, **common)


def clear_session_cookies(response: Response) -> None:
    kwargs = {"path": "/api/auth"}
    if settings.cookie_domain:
        kwargs["domain"] = settings.cookie_domain
    response.delete_cookie(settings.refresh_cookie_name, **kwargs)
    response.delete_cookie(settings.csrf_cookie_name, **kwargs)


def rotate_session(
    db: Session, raw_refresh: str, response: Response, request: Request | None = None
) -> tuple[User, str, int]:
    """Exchange a refresh token for a new one plus a fresh access token.

    Rotation is single-use. Presenting a token that has already been exchanged
    means either a replay or a stolen cookie, and the only safe response is to
    revoke every token descended from that login rather than guess which of
    the two holders is legitimate.
    """
    token_hash = hash_refresh_token(raw_refresh)
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))

    if record is None:
        raise Unauthorized("Your session has expired. Please log in again.")

    if record.used_at is not None:
        _revoke_family(db, record.family_id)
        raise Unauthorized("Your session was ended for security reasons. Please log in again.")

    if record.revoked_at is not None or as_utc(record.expires_at) <= utcnow():
        raise Unauthorized("Your session has expired. Please log in again.")

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Your session is no longer valid. Please log in again.")

    record.used_at = utcnow()
    remaining = as_utc(record.expires_at) - utcnow()
    db.flush()

    raw_next = generate_refresh_token()
    ip_address, user_agent = _client_meta(request)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_next),
            family_id=record.family_id,
            # The new token inherits the original expiry, so refreshing
            # forever cannot extend a session past its intended lifetime.
            expires_at=utcnow() + remaining,
            ip_address=ip_address,
            user_agent=user_agent,
        )
    )
    db.commit()

    _set_auth_cookies(response, raw_next, max_age=max(int(remaining.total_seconds()), 0))
    access_token, expires_in = create_access_token(user.id)
    return user, access_token, expires_in


def revoke_token(db: Session, raw_refresh: str | None) -> None:
    """Log out this device only."""
    if not raw_refresh:
        return
    record = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_refresh))
    )
    if record is not None and record.revoked_at is None:
        record.revoked_at = utcnow()
        db.commit()


def revoke_all_for_user(db: Session, user_id: int) -> int:
    """Log out everywhere — used on suspension and password-related changes."""
    result = db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()
    return result.rowcount or 0


def _revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()


def purge_expired(db: Session) -> int:
    """Delete tokens that can no longer be used, so the table stays small."""
    expired = db.scalars(
        select(RefreshToken).where(RefreshToken.expires_at <= utcnow())
    ).all()
    for record in expired:
        db.delete(record)
    if expired:
        db.commit()
    return len(expired)
