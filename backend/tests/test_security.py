"""Security behaviour: headers, CSRF, rate limits, sanitisation, injection."""

import pytest

from app.core.sanitize import clean_address, clean_line, clean_text, strip_html
from tests.conftest import ESCROW_PAYLOAD


# --- Secure headers --------------------------------------------------------


def test_security_headers_are_set(client):
    headers = client.get("/api/health").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"
    assert "content-security-policy" in headers
    assert "camera=()" in headers["permissions-policy"]
    # An authenticated API response must never sit in a shared cache.
    assert headers["cache-control"] == "no-store"


def test_every_response_carries_a_request_id(client):
    response = client.get("/api/health")
    assert response.headers["x-request-id"]


def test_an_inbound_request_id_is_preserved(client):
    """So a request can be followed across nginx and the application."""
    response = client.get("/api/health", headers={"X-Request-ID": "trace-me-123"})
    assert response.headers["x-request-id"] == "trace-me-123"


def test_hsts_is_only_sent_in_production(client, monkeypatch):
    assert "strict-transport-security" not in client.get("/api/health").headers

    monkeypatch.setattr("app.config.settings.app_env", "production")
    assert "strict-transport-security" in client.get("/api/health").headers


# --- CSRF ------------------------------------------------------------------


def test_refresh_requires_the_csrf_header(client, registered):
    """The cookie alone is not enough — a cross-site form cannot set a header."""
    assert client.post("/api/auth/refresh").status_code == 403


def test_refresh_rejects_a_mismatched_csrf_token(client, registered):
    from app.config import settings

    response = client.post(
        "/api/auth/refresh", headers={settings.csrf_header_name: "not-the-cookie-value"}
    )
    assert response.status_code == 403


def test_refresh_rotates_the_session(client, registered):
    from app.config import settings

    csrf = client.cookies.get(settings.csrf_cookie_name)
    before = client.cookies.get(settings.refresh_cookie_name)

    response = client.post("/api/auth/refresh", headers={settings.csrf_header_name: csrf})
    assert response.status_code == 200
    assert response.json()["access_token"]
    assert client.cookies.get(settings.refresh_cookie_name) != before


def test_a_replayed_refresh_token_kills_the_whole_session(client, registered):
    """Two holders of one token means it leaked; revoke rather than guess."""
    from app.config import settings

    csrf = client.cookies.get(settings.csrf_cookie_name)
    stolen = client.cookies.get(settings.refresh_cookie_name)

    # Legitimate rotation.
    assert client.post("/api/auth/refresh", headers={settings.csrf_header_name: csrf}).status_code == 200

    # Rotation issues a fresh CSRF token too, so re-read it.
    live_csrf = client.cookies.get(settings.csrf_cookie_name)
    live_refresh = client.cookies.get(settings.refresh_cookie_name)

    # The attacker replays the old token...
    client.cookies.set(settings.refresh_cookie_name, stolen)
    replay = client.post("/api/auth/refresh", headers={settings.csrf_header_name: live_csrf})
    assert replay.status_code == 401

    # ...and the legitimate holder's newer token is revoked along with it.
    client.cookies.set(settings.refresh_cookie_name, live_refresh)
    follow_up = client.post("/api/auth/refresh", headers={settings.csrf_header_name: live_csrf})
    assert follow_up.status_code == 401


def test_logout_revokes_the_refresh_token(client, registered):
    from app.config import settings

    csrf = client.cookies.get(settings.csrf_cookie_name)
    refresh_token = client.cookies.get(settings.refresh_cookie_name)
    client.post("/api/auth/logout", headers={settings.csrf_header_name: csrf})

    # Logout clears both cookies. Put them back to prove the *token* is dead,
    # not merely that the browser forgot it.
    client.cookies.set(settings.csrf_cookie_name, csrf)
    client.cookies.set(settings.refresh_cookie_name, refresh_token)

    response = client.post("/api/auth/refresh", headers={settings.csrf_header_name: csrf})
    assert response.status_code == 401


# --- Rate limiting ---------------------------------------------------------


def test_login_is_rate_limited(client, registered):
    """Credential stuffing must not get unlimited attempts."""
    statuses = [
        client.post(
            "/api/auth/login", json={"identifier": "alice_01", "password": "wrongpass1"}
        ).status_code
        for _ in range(12)
    ]
    assert 429 in statuses
    assert statuses.count(401) <= 10


def test_a_rate_limited_response_says_when_to_retry(client, registered):
    for _ in range(12):
        response = client.post(
            "/api/auth/login", json={"identifier": "alice_01", "password": "wrongpass1"}
        )
        if response.status_code == 429:
            assert int(response.headers["retry-after"]) > 0
            assert response.headers["x-ratelimit-remaining"] == "0"
            assert "too many" in response.json()["detail"].lower()
            return
    pytest.fail("Rate limit never triggered")


def test_registration_is_rate_limited(client):
    statuses = [
        client.post(
            "/api/auth/register",
            json={
                "username": f"spam_{index}",
                "email": f"spam{index}@example.com",
                "password": "hunter2pass",
            },
        ).status_code
        for index in range(8)
    ]
    assert 429 in statuses


def test_the_limit_can_be_turned_off(client, registered, monkeypatch):
    monkeypatch.setattr("app.config.settings.rate_limit_enabled", False)
    statuses = [
        client.post(
            "/api/auth/login", json={"identifier": "alice_01", "password": "wrongpass1"}
        ).status_code
        for _ in range(12)
    ]
    assert 429 not in statuses


def test_forged_forwarded_headers_are_ignored_by_default(client, registered):
    """Otherwise anyone could rotate X-Forwarded-For to reset their bucket."""
    statuses = [
        client.post(
            "/api/auth/login",
            json={"identifier": "alice_01", "password": "wrongpass1"},
            headers={"X-Forwarded-For": f"10.0.0.{index}"},
        ).status_code
        for index in range(12)
    ]
    assert 429 in statuses


# --- Input sanitisation ----------------------------------------------------


def test_strip_html_removes_tags_but_keeps_text():
    assert strip_html("<b>hello</b>") == "hello"
    assert "<script>" not in strip_html("<script>alert(1)</script>")


def test_clean_text_defangs_markup():
    assert "<" not in clean_text("<img src=x onerror=alert(1)>")


def test_clean_text_strips_invisible_characters():
    """Zero-width and bidi characters are used to spoof and to hide content."""
    assert clean_text("ad​min") == "admin"
    assert "‮" not in clean_text("total: 100‮")


def test_clean_text_folds_homoglyphs_before_stripping():
    """A fullwidth '<' must not smuggle a tag past the stripper."""
    assert "script" not in clean_text("＜script＞alert(1)＜/script＞").lower()


def test_clean_line_collapses_newlines():
    assert clean_line("one\ntwo\nthree") == "one two three"


def test_clean_text_preserves_deliberate_paragraphs():
    assert clean_text("one\n\ntwo", allow_newlines=True) == "one\n\ntwo"


def test_clean_address_rejects_anything_but_address_characters():
    assert clean_address("bc1qexampleaddress0000") == "bc1qexampleaddress0000"
    for bad in ["<script>alert(1)</script>", "addr with spaces", "a" * 300, "ab"]:
        with pytest.raises(ValueError):
            clean_address(bad)


def test_markup_in_an_escrow_title_is_neutralised(buyer):
    created = buyer.post(
        "/api/escrows",
        json={
            **ESCROW_PAYLOAD,
            "title": "<script>alert('xss')</script> Genuine item",
            "description": "<img src=x onerror=alert(1)> Real description",
        },
    ).json()
    assert "<script>" not in created["title"]
    assert "<img" not in created["description"]


def test_markup_in_a_chat_message_is_neutralised(buyer, escrow):
    from tests.test_chat import drain_until, open_socket

    with open_socket(buyer, escrow["id"]) as socket:
        drain_until(socket, "ready")
        socket.send_json({"type": "message", "body": "<script>alert('xss')</script>"})
        message = drain_until(socket, "message")["message"]

    assert "<script>" not in message["body"]


# --- SQL injection ---------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        "'; DROP TABLE escrows; --",
        "' OR '1'='1",
        "%' UNION SELECT * FROM users --",
    ],
)
def test_search_is_not_injectable(buyer, escrow, payload):
    """Every query goes through SQLAlchemy's parameter binding."""
    response = buyer.get("/api/escrows", params={"q": payload})
    assert response.status_code == 200
    assert response.json()["total"] == 0

    # The table is still there and the data is intact.
    assert buyer.get("/api/escrows").json()["total"] == 1


def test_injection_in_a_username_lookup_is_harmless(client, registered):
    response = client.get(
        "/api/auth/availability", params={"field": "username", "value": "' OR 1=1 --"}
    )
    assert response.status_code == 200
    assert response.json()["available"] is True


# --- Error handling --------------------------------------------------------


def test_errors_never_leak_internals(buyer):
    response = buyer.get("/api/escrows/not-a-uuid")
    assert response.status_code == 422
    body = response.json()
    assert "Traceback" not in str(body)
    assert body["request_id"]


def test_unknown_routes_return_a_clean_404(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert isinstance(response.json()["detail"], str)


# --- Password storage ------------------------------------------------------


def test_passwords_are_never_returned_anywhere(staff, buyer):
    listing = staff.get("/api/admin/users").json()
    serialised = str(listing)
    assert "password" not in serialised.lower()
    assert "$2b$" not in serialised
