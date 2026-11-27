"""Registration, login, refresh and session endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select

from app.config import settings
from app.core.deps import CurrentUser, DbSession, verify_csrf
from app.core.ratelimit import RateLimit
from app.core.security import DUMMY_PASSWORD_HASH, hash_password, verify_password
from app.core.timeutils import utcnow
from app.models import User
from app.schemas import AvailabilityResponse, Token, UserCreate, UserLogin, UserRead
from app.services import auth as auth_service

router = APIRouter(prefix="/api/auth", tags=["auth"])

_login_limit = RateLimit("login", settings.rate_limit_login)
_register_limit = RateLimit("register", settings.rate_limit_register)
_refresh_limit = RateLimit("refresh", settings.rate_limit_refresh)


def _find_by_username(db: DbSession, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username.strip().lower()))


def _find_by_email(db: DbSession, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.strip().lower()))


@router.post(
    "/register",
    response_model=Token,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_register_limit)],
    summary="Create an account",
)
def register(
    payload: UserCreate, db: DbSession, request: Request, response: Response
) -> Token:
    """Create an account. No email, phone or KYC verification is performed."""
    if _find_by_username(db, payload.username) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That username is already taken.",
        )
    if _find_by_email(db, payload.email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that email already exists.",
        )

    try:
        hashed = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    user = User(
        username=payload.username.lower(),
        display_username=payload.username,
        email=payload.email.lower(),
        hashed_password=hashed,
        last_login_at=utcnow(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    access_token, expires_in = auth_service.issue_session(db, user, response, request)
    return Token(
        access_token=access_token, expires_in=expires_in, user=UserRead.model_validate(user)
    )


@router.post(
    "/login",
    response_model=Token,
    dependencies=[Depends(_login_limit)],
    summary="Log in with a username or email",
)
def login(payload: UserLogin, db: DbSession, request: Request, response: Response) -> Token:
    """Log in with either a username or an email address."""
    identifier = payload.identifier.strip().lower()
    user = _find_by_email(db, identifier) if "@" in identifier else _find_by_username(db, identifier)

    # Always run a hash comparison so the response time does not reveal
    # whether the account exists.
    hashed = user.hashed_password if user else DUMMY_PASSWORD_HASH
    password_ok = verify_password(payload.password, hashed)

    if user is None or not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been suspended. Contact support if you believe "
            "this is a mistake.",
        )

    user.last_login_at = utcnow()
    db.commit()
    db.refresh(user)

    access_token, expires_in = auth_service.issue_session(
        db, user, response, request, remember_me=payload.remember_me
    )
    return Token(
        access_token=access_token, expires_in=expires_in, user=UserRead.model_validate(user)
    )


@router.post(
    "/refresh",
    response_model=Token,
    dependencies=[Depends(_refresh_limit), Depends(verify_csrf)],
    summary="Exchange the refresh cookie for a new access token",
)
def refresh(db: DbSession, request: Request, response: Response) -> Token:
    """Rotate the session.

    Authenticates from the HttpOnly refresh cookie rather than a bearer token,
    which is why this is the one endpoint that needs the CSRF check.
    """
    raw = request.cookies.get(settings.refresh_cookie_name)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No active session. Please log in.",
        )

    user, access_token, expires_in = auth_service.rotate_session(db, raw, response, request)
    return Token(
        access_token=access_token, expires_in=expires_in, user=UserRead.model_validate(user)
    )


@router.get("/me", response_model=UserRead, summary="The signed-in user")
def read_current_user(current_user: CurrentUser) -> User:
    return current_user


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_csrf)],
    summary="End this session",
)
def logout(db: DbSession, request: Request, response: Response) -> dict[str, str]:
    """Revoke the refresh token and clear the cookies.

    Deliberately does not require a valid access token: a user whose access
    token has already expired still needs to be able to log out.
    """
    auth_service.revoke_token(db, request.cookies.get(settings.refresh_cookie_name))
    auth_service.clear_session_cookies(response)
    return {"detail": "Logged out successfully."}


@router.post("/logout-all", summary="End every session for this account")
def logout_everywhere(
    current_user: CurrentUser, db: DbSession, response: Response
) -> dict[str, str]:
    revoked = auth_service.revoke_all_for_user(db, current_user.id)
    auth_service.clear_session_cookies(response)
    return {"detail": f"Signed out of {revoked} session(s)."}


@router.get(
    "/availability",
    response_model=AvailabilityResponse,
    summary="Check whether a username or email is free",
)
def check_availability(
    db: DbSession,
    field: str = Query(pattern="^(username|email)$"),
    value: str = Query(min_length=3, max_length=255),
) -> AvailabilityResponse:
    """Powers the live "is this taken?" hint on the registration form."""
    normalized = value.strip().lower()
    if field == "username":
        taken = _find_by_username(db, normalized) is not None
    else:
        taken = _find_by_email(db, normalized) is not None
    return AvailabilityResponse(field=field, value=value, available=not taken)


@router.get("/stats", tags=["public"], summary="Public member count")
def public_stats(db: DbSession) -> dict[str, int]:
    """Registered-member count, shown on the landing page.

    The platform's own escrow-admin account is a system user, not a member,
    so it is excluded from the public figure.
    """
    members = db.scalar(
        select(func.count(User.id)).where(
            User.username != settings.escrow_admin_username.lower()
        )
    )
    return {"members": members or 0}
