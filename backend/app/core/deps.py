"""Shared FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import csrf_tokens_match, decode_access_token
from app.database import get_db
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False)

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials.",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None or not credentials.credentials:
        raise CREDENTIALS_ERROR

    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise CREDENTIALS_ERROR

    subject = payload.get("sub")
    if subject is None or not str(subject).isdigit():
        raise CREDENTIALS_ERROR

    user = db.get(User, int(subject))
    if user is None:
        raise CREDENTIALS_ERROR
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been suspended. Contact support if you believe "
            "this is a mistake.",
        )

    # Recorded so the access log and the rate limiter can attribute the
    # request to a person rather than to a shared IP address.
    request.state.user_id = user.id
    return user


def get_optional_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User | None:
    """Resolve the caller if they are signed in, otherwise return None.

    Used by endpoints that render differently for guests — the invitation
    preview shows what is on offer to anyone holding the link, but only says
    "you can accept this" to a signed-in user.
    """
    try:
        return get_current_user(request, credentials, db)
    except HTTPException:
        return None


def require_staff(current_user: Annotated[User, Depends(get_current_user)]) -> User:
    """Gate for the admin area.

    Deliberately returns 404, not 403: confirming that `/api/admin/...` exists
    tells an attacker the endpoint is worth attacking. Staff know where it is.
    """
    if not current_user.is_staff:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    return current_user


def verify_csrf(request: Request) -> None:
    """Double-submit CSRF check for cookie-authenticated endpoints.

    Only the refresh and logout endpoints authenticate from a cookie; every
    other route uses a bearer token, which a cross-site request cannot attach.
    A forged request can carry the cookie but cannot read it to set the
    matching header, because reading it cross-origin is what the same-origin
    policy forbids.
    """
    cookie_value = request.cookies.get(settings.csrf_cookie_name)
    header_value = request.headers.get(settings.csrf_header_name)

    if not csrf_tokens_match(cookie_value, header_value):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing or invalid CSRF token. Please reload the page and try again.",
        )


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[User | None, Depends(get_optional_user)]
StaffUser = Annotated[User, Depends(require_staff)]
DbSession = Annotated[Session, Depends(get_db)]
