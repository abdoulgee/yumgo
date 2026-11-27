"""Tests for registration, login and session handling."""

import pytest


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


# --- Registration ---------------------------------------------------------


def test_register_returns_token_and_user(registered):
    assert registered["token_type"] == "bearer"
    assert registered["access_token"]
    # Casing typed at signup is preserved for display, email is normalised.
    assert registered["user"]["username"] == "Alice_01"
    assert registered["user"]["email"] == "alice@example.com"


def test_register_never_leaks_the_password_hash(registered):
    assert "password" not in registered["user"]
    assert "hashed_password" not in registered["user"]


def test_password_is_hashed_not_stored_plaintext(client, registered):
    """The stored credential must not be the plaintext password."""
    from app.database import get_db
    from app.main import app

    db = next(app.dependency_overrides[get_db]())
    from app.models import User

    user = db.query(User).first()
    assert user.hashed_password != registered["credentials"]["password"]
    assert user.hashed_password.startswith("$2b$")


def test_username_uniqueness_is_case_insensitive(client, registered):
    response = client.post(
        "/api/auth/register",
        json={"username": "alice_01", "email": "other@example.com", "password": "hunter2pass"},
    )
    assert response.status_code == 409
    assert "username" in response.json()["detail"].lower()


def test_email_uniqueness_is_case_insensitive(client, registered):
    response = client.post(
        "/api/auth/register",
        json={"username": "bob", "email": "ALICE@example.com", "password": "hunter2pass"},
    )
    assert response.status_code == 409
    assert "email" in response.json()["detail"].lower()


@pytest.mark.parametrize(
    "password",
    ["short1", "abcdefghij", "1234567890"],  # too short, no digit, no letter
)
def test_weak_passwords_are_rejected(client, password):
    response = client.post(
        "/api/auth/register",
        json={"username": "bob", "email": "bob@example.com", "password": password},
    )
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)


@pytest.mark.parametrize("username", ["ab", "has space", "sym!bol", "a" * 33])
def test_invalid_usernames_are_rejected(client, username):
    response = client.post(
        "/api/auth/register",
        json={"username": username, "email": "bob@example.com", "password": "hunter2pass"},
    )
    assert response.status_code == 422


def test_invalid_email_is_rejected(client):
    response = client.post(
        "/api/auth/register",
        json={"username": "bob", "email": "not-an-email", "password": "hunter2pass"},
    )
    assert response.status_code == 422


# --- Login ----------------------------------------------------------------


def test_login_with_username(client, registered):
    response = client.post(
        "/api/auth/login",
        json={"identifier": "ALICE_01", "password": "hunter2pass"},
    )
    assert response.status_code == 200
    assert response.json()["access_token"]


def test_login_with_email(client, registered):
    response = client.post(
        "/api/auth/login",
        json={"identifier": "alice@example.com", "password": "hunter2pass"},
    )
    assert response.status_code == 200


def test_remember_me_lengthens_the_refresh_cookie(client, registered):
    """Access tokens are always short-lived; "remember me" extends the refresh
    cookie, which is the thing that actually carries the session."""
    from app.config import settings

    def cookie_max_age(remember: bool) -> int:
        response = client.post(
            "/api/auth/login",
            json={
                "identifier": "alice_01",
                "password": "hunter2pass",
                "remember_me": remember,
            },
        )
        header = next(
            value
            for key, value in response.headers.multi_items()
            if key.lower() == "set-cookie" and value.startswith(settings.refresh_cookie_name)
        )
        return int(header.split("Max-Age=")[1].split(";")[0])

    assert cookie_max_age(True) > cookie_max_age(False)


def test_access_token_lifetime_is_short(client, registered):
    """A token that cannot be revoked must not live long."""
    assert registered["expires_in"] <= 30 * 60


def test_refresh_cookie_is_httponly(client, registered):
    """Script must not be able to read the refresh token, so XSS cannot steal it."""
    from app.config import settings

    header = next(
        value
        for key, value in client.post(
            "/api/auth/login", json={"identifier": "alice_01", "password": "hunter2pass"}
        ).headers.multi_items()
        if key.lower() == "set-cookie" and value.startswith(settings.refresh_cookie_name)
    )
    assert "HttpOnly" in header


def test_wrong_password_is_rejected(client, registered):
    response = client.post(
        "/api/auth/login", json={"identifier": "alice_01", "password": "wrongpass1"}
    )
    assert response.status_code == 401


def test_unknown_account_gives_the_same_error_as_a_wrong_password(client, registered):
    """The message must not reveal whether the account exists."""
    unknown = client.post("/api/auth/login", json={"identifier": "ghost", "password": "hunter2pass"})
    wrong = client.post("/api/auth/login", json={"identifier": "alice_01", "password": "wrongpass1"})
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json()["detail"] == wrong.json()["detail"]


# --- Session --------------------------------------------------------------


def test_me_requires_a_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_rejects_a_garbage_token(client):
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.token"})
    assert response.status_code == 401


def test_me_returns_the_current_user(client, registered):
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {registered['access_token']}"},
    )
    assert response.status_code == 200
    assert response.json()["username"] == "Alice_01"


def test_expired_token_is_rejected(client, registered, monkeypatch):
    from app.core import security

    monkeypatch.setattr(security.settings, "access_token_expire_minutes", -1)
    token, _ = security.create_access_token(registered["user"]["id"])
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_token_signed_with_another_key_is_rejected(client, registered):
    import jwt

    forged = jwt.encode({"sub": "1", "type": "access"}, "attacker-key", algorithm="HS256")
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_logout_requires_the_csrf_header(client, registered):
    """Logout authenticates from the cookie, so it needs CSRF protection.

    It deliberately does not require a valid access token: someone whose
    access token has already expired still needs to be able to sign out.
    """
    from app.config import settings

    assert client.post("/api/auth/logout").status_code == 403

    csrf = client.cookies.get(settings.csrf_cookie_name)
    response = client.post("/api/auth/logout", headers={settings.csrf_header_name: csrf})
    assert response.status_code == 200


# --- Helpers --------------------------------------------------------------


def test_availability_reports_taken_and_free_names(client, registered):
    taken = client.get("/api/auth/availability", params={"field": "username", "value": "ALICE_01"})
    free = client.get("/api/auth/availability", params={"field": "username", "value": "bobby"})
    assert taken.json()["available"] is False
    assert free.json()["available"] is True


def test_stats_counts_members(client, registered):
    """The escrow-admin system account is excluded from the public figure."""
    assert client.get("/api/auth/stats").json()["members"] == 1
