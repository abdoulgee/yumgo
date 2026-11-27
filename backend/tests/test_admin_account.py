"""The platform's own Escrow Admin account.

This account is both the neutral third party seated in every escrow and the
administrator login. It previously had neither staff access nor a usable
password, which left an "admin" able to see everything and change nothing.
"""

from sqlalchemy import select

from app.core.security import hash_password, verify_password
from app.models import User
from app.services import escrows as escrow_service


def _admin_row(db_factory) -> User:
    db = db_factory()
    try:
        return db.scalar(select(User).where(User.username == "escrow_admin"))
    finally:
        db.close()


def test_escrow_admin_is_created_with_staff_access(client, db_factory):
    """Without this the account can read every escrow and act on none."""
    db = db_factory()
    admin = escrow_service.ensure_admin_user(db)
    db.close()
    assert admin.is_staff is True


def test_configured_password_lets_the_admin_sign_in(client, db_factory, monkeypatch):
    monkeypatch.setattr("app.config.settings.escrow_admin_password", "admin123123")

    db = db_factory()
    escrow_service.ensure_admin_user(db)
    db.close()

    response = client.post(
        "/api/auth/login", json={"identifier": "escrow_admin", "password": "admin123123"}
    )
    assert response.status_code == 200
    assert response.json()["user"]["is_staff"] is True


def test_the_admin_can_actually_use_the_admin_api(client, db_factory, monkeypatch):
    monkeypatch.setattr("app.config.settings.escrow_admin_password", "admin123123")
    db = db_factory()
    escrow_service.ensure_admin_user(db)
    db.close()

    token = client.post(
        "/api/auth/login", json={"identifier": "escrow_admin", "password": "admin123123"}
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    for path in ("/api/admin/stats", "/api/admin/users", "/api/admin/transactions",
                 "/api/admin/wallets", "/api/admin/audit", "/api/admin/messages"):
        assert client.get(path, headers=headers).status_code == 200, path


def test_changing_the_configured_password_takes_effect_on_restart(
    client, db_factory, monkeypatch
):
    """The old code returned early for an existing account, so a password
    change in configuration silently did nothing."""
    db = db_factory()
    escrow_service.ensure_admin_user(db)
    db.close()

    monkeypatch.setattr("app.config.settings.escrow_admin_password", "a-new-password-2026")
    db = db_factory()
    escrow_service.ensure_admin_user(db)  # simulates the next boot
    db.close()

    response = client.post(
        "/api/auth/login",
        json={"identifier": "escrow_admin", "password": "a-new-password-2026"},
    )
    assert response.status_code == 200


def test_an_older_account_without_staff_access_is_repaired(client, db_factory, monkeypatch):
    """Self-healing for databases created by an earlier build."""
    monkeypatch.setattr("app.config.settings.escrow_admin_password", "admin123123")
    db = db_factory()
    escrow_service.ensure_admin_user(db)
    db.close()

    # Regress the row to the old broken shape.
    db = db_factory()
    admin = db.scalar(select(User).where(User.username == "escrow_admin"))
    admin.is_staff = False
    admin.hashed_password = hash_password("something-else-entirely")
    db.commit()
    db.close()

    db = db_factory()
    repaired = escrow_service.ensure_admin_user(db)
    db.close()

    assert repaired.is_staff is True
    assert verify_password("admin123123", repaired.hashed_password)


def test_the_admin_cannot_be_locked_out_of_its_own_platform(client, db_factory, monkeypatch):
    monkeypatch.setattr("app.config.settings.escrow_admin_password", "admin123123")
    db = db_factory()
    escrow_service.ensure_admin_user(db)
    db.close()

    db = db_factory()
    admin = db.scalar(select(User).where(User.username == "escrow_admin"))
    admin.is_active = False
    db.commit()
    db.close()

    db = db_factory()
    assert escrow_service.ensure_admin_user(db).is_active is True
    db.close()


def test_a_fresh_account_with_no_password_cannot_be_signed_into(
    client, db_factory, monkeypatch
):
    """The seat in every escrow still exists, but nobody can sign in as it."""
    monkeypatch.setattr("app.config.settings.escrow_admin_password", "")

    # App startup already created the account from the real configuration;
    # remove it so this exercises the fresh-install path.
    db = db_factory()
    existing = db.scalar(select(User).where(User.username == "escrow_admin"))
    if existing is not None:
        db.delete(existing)
        db.commit()
    admin = escrow_service.ensure_admin_user(db)
    db.close()

    assert admin.is_staff is True
    assert client.post(
        "/api/auth/login", json={"identifier": "escrow_admin", "password": "admin123123"}
    ).status_code == 401


def test_clearing_the_password_does_not_wipe_a_working_login(client, db_factory, monkeypatch):
    """Emptying the variable must not lock an operator out of their platform.

    Rotating the password means setting a new one, not unsetting the old.
    """
    monkeypatch.setattr("app.config.settings.escrow_admin_password", "admin123123")
    db = db_factory()
    escrow_service.ensure_admin_user(db)
    db.close()

    monkeypatch.setattr("app.config.settings.escrow_admin_password", "")
    db = db_factory()
    escrow_service.ensure_admin_user(db)
    db.close()

    assert client.post(
        "/api/auth/login", json={"identifier": "escrow_admin", "password": "admin123123"}
    ).status_code == 200


# --- In-escrow powers ------------------------------------------------------


def _admin_actor(client, db_factory, monkeypatch):
    from tests.conftest import Actor

    monkeypatch.setattr("app.config.settings.escrow_admin_password", "admin123123")
    db = db_factory()
    escrow_service.ensure_admin_user(db)
    db.close()

    payload = client.post(
        "/api/auth/login", json={"identifier": "escrow_admin", "password": "admin123123"}
    ).json()
    return Actor(client, payload)


def test_admin_sees_actions_inside_an_escrow(client, db_factory, monkeypatch, active_escrow):
    """Previously the Escrow Admin seat carried no actions at all."""
    admin = _admin_actor(client, db_factory, monkeypatch)
    detail = admin.get(f"/api/escrows/{active_escrow['id']}").json()

    assert detail["my_role"] == "ADMIN"
    assert "release_first" in detail["available_actions"]
    assert "close" in detail["available_actions"]


def test_admin_records_the_payout_to_the_seller(client, db_factory, monkeypatch, active_escrow):
    admin = _admin_actor(client, db_factory, monkeypatch)
    response = admin.post(
        f"/api/escrows/{active_escrow['id']}/actions/release_first", json={"note": ""}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "PARTIALLY_RELEASED"


def test_admin_can_close_a_funded_escrow_from_inside_it(
    client, db_factory, monkeypatch, active_escrow
):
    """The trading parties cannot end an escrow at all; the admin can."""
    admin = _admin_actor(client, db_factory, monkeypatch)
    response = admin.post(
        f"/api/escrows/{active_escrow['id']}/actions/close", json={"note": "Dispute resolved."}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "CLOSED"


def test_the_trading_parties_still_cannot_end_a_funded_escrow(buyer, seller, active_escrow):
    """The admin gaining power must not hand it to everyone else."""
    escrow_id = active_escrow["id"]
    for actor in (buyer, seller):
        for action in ("close", "cancel"):
            assert actor.post(
                f"/api/escrows/{escrow_id}/actions/{action}", json={"note": ""}
            ).status_code in (403, 409)
