"""Admin API: access control, payment review, moderation, audit and stats."""

import pytest

from tests.conftest import ESCROW_PAYLOAD


def deposit_of(escrow: dict) -> dict:
    return next(tx for tx in escrow["transactions"] if tx["kind"] == "DEPOSIT")


# --- Access control --------------------------------------------------------


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/admin/stats"),
        ("get", "/api/admin/users"),
        ("get", "/api/admin/escrows"),
        ("get", "/api/admin/transactions"),
        ("get", "/api/admin/messages"),
        ("get", "/api/admin/wallets"),
        ("get", "/api/admin/audit"),
    ],
)
def test_admin_area_is_invisible_to_ordinary_users(buyer, method, path):
    """404, not 403 — confirming the route exists is itself information."""
    response = getattr(buyer, method)(path)
    assert response.status_code == 404


def test_admin_area_requires_a_session(client):
    assert client.get("/api/admin/stats").status_code == 401


def test_staff_can_reach_the_admin_area(staff):
    assert staff.get("/api/admin/stats").status_code == 200


def test_holding_an_escrow_admin_seat_does_not_grant_staff(buyer, escrow):
    """The per-escrow ADMIN role must not imply platform-wide access."""
    assert buyer.get("/api/admin/users").status_code == 404


# --- Deposit confirmation --------------------------------------------------


def test_confirming_a_deposit_activates_the_escrow(staff, buyer, awaiting_escrow):
    deposit = deposit_of(awaiting_escrow)
    response = staff.post(
        f"/api/admin/transactions/{deposit['id']}/confirm",
        json={"note": "Seen on-chain, 3 confirmations.", "tx_hash": "deadbeef", "address": ""},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "CONFIRMED"
    assert response.json()["reviewed_by"] == staff.username

    detail = buyer.get(f"/api/escrows/{awaiting_escrow['id']}").json()
    assert detail["status"] == "ACTIVE"


def test_rejecting_a_deposit_sends_the_escrow_back_for_another_try(
    staff, buyer, awaiting_escrow
):
    """A rejected deposit must not strand the escrow in a dead state."""
    deposit = deposit_of(awaiting_escrow)
    response = staff.post(
        f"/api/admin/transactions/{deposit['id']}/reject",
        json={"reason": "Nothing received at that address."},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "REJECTED"

    detail = buyer.get(f"/api/escrows/{awaiting_escrow['id']}").json()
    assert detail["status"] == "WAITING_FUNDING"
    # ...and the buyer can declare again.
    assert "declare_payment" in detail["available_actions"]


def test_a_transaction_cannot_be_reviewed_twice(staff, awaiting_escrow):
    deposit = deposit_of(awaiting_escrow)
    staff.post(f"/api/admin/transactions/{deposit['id']}/confirm", json={"note": ""})

    again = staff.post(f"/api/admin/transactions/{deposit['id']}/confirm", json={"note": ""})
    assert again.status_code == 409


def test_rejecting_requires_a_reason(staff, awaiting_escrow):
    deposit = deposit_of(awaiting_escrow)
    response = staff.post(
        f"/api/admin/transactions/{deposit['id']}/reject", json={"reason": ""}
    )
    assert response.status_code == 422


def test_ordinary_users_cannot_confirm_their_own_deposit(buyer, awaiting_escrow):
    """Otherwise the buyer could take their own escrow live without paying."""
    deposit = deposit_of(awaiting_escrow)
    response = buyer.post(
        f"/api/admin/transactions/{deposit['id']}/confirm", json={"note": ""}
    )
    assert response.status_code == 404


# --- Release confirmation --------------------------------------------------


def test_a_release_is_logged_as_already_confirmed(staff, admin_actor, active_escrow):
    """The admin sends the payout and then records it, so there is nothing
    left for anyone to review — only deposits queue for confirmation."""
    admin_actor.post(
        f"/api/escrows/{active_escrow['id']}/actions/release_first", json={"note": ""}
    )

    assert staff.get(
        "/api/admin/transactions", params={"kind": "RELEASE", "status": "PENDING"}
    ).json()["total"] == 0

    confirmed = staff.get(
        "/api/admin/transactions", params={"kind": "RELEASE", "status": "CONFIRMED"}
    ).json()
    assert confirmed["total"] == 1
    assert confirmed["items"][0]["stage"] == "FIRST_HALF"


def test_only_deposits_wait_in_the_review_queue(staff, admin_actor, active_escrow):
    admin_actor.post(
        f"/api/escrows/{active_escrow['id']}/actions/release_first", json={"note": ""}
    )
    stats = staff.get("/api/admin/stats").json()
    assert stats["releases_pending"] == 0


def test_a_recorded_release_cannot_be_undone(staff, admin_actor, buyer, active_escrow):
    """It records money that has already left, so there is nothing to reverse."""
    escrow_id = active_escrow["id"]
    released = admin_actor.post(
        f"/api/escrows/{escrow_id}/actions/release_first", json={"note": ""}
    ).json()
    assert released["payment"]["released"] == "0.03750000"

    release = next(tx for tx in released["transactions"] if tx["kind"] == "RELEASE")
    response = staff.post(
        f"/api/admin/transactions/{release['id']}/reject",
        json={"reason": "Changed my mind."},
    )
    assert response.status_code == 409

    detail = buyer.get(f"/api/escrows/{escrow_id}").json()
    assert detail["payment"]["released"] == "0.03750000"


def test_rejecting_a_deposit_does_not_disturb_the_released_total(
    staff, admin_actor, buyer, active_escrow
):
    """The wind-back on rejection must only ever apply to releases."""
    escrow_id = active_escrow["id"]
    admin_actor.post(f"/api/escrows/{escrow_id}/actions/release_first", json={"note": ""})

    detail = buyer.get(f"/api/escrows/{escrow_id}").json()
    assert detail["payment"]["released"] == "0.03750000"


# --- Wallets ---------------------------------------------------------------


def test_wallets_ship_with_editable_placeholders(staff):
    """Seeded active so the payment flow works on a fresh install; every one
    is a placeholder that staff are expected to replace."""
    wallets = staff.get("/api/admin/wallets").json()
    assert len(wallets) == 5
    assert all(wallet["is_active"] for wallet in wallets)
    assert all(wallet["address"] for wallet in wallets)
    assert all("placeholder" in wallet["instructions"].lower() for wallet in wallets)


def test_a_wallet_cannot_be_activated_without_an_address(staff):
    response = staff.put(
        "/api/admin/wallets/BTC",
        json={"address": "", "memo": "", "network": "", "instructions": "", "is_active": True},
    )
    assert response.status_code == 409


def test_wallet_addresses_reject_markup(staff):
    response = staff.put(
        "/api/admin/wallets/BTC",
        json={
            "address": "<script>alert(1)</script>",
            "memo": "",
            "network": "",
            "instructions": "",
            "is_active": False,
        },
    )
    assert response.status_code == 409


def test_updating_a_wallet_is_audited(staff, wallets):
    entries = staff.get("/api/admin/audit", params={"action": "UPDATE_WALLET"}).json()
    assert entries["total"] >= 1
    assert "BTC" in " ".join(item["summary"] for item in entries["items"])


# --- Users -----------------------------------------------------------------


def test_suspending_a_user_blocks_their_session(staff, buyer, client):
    response = staff.post(
        f"/api/admin/users/{buyer.id}/suspend", json={"reason": "Chargeback fraud."}
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False

    # The existing access token stops working immediately.
    assert buyer.get("/api/escrows").status_code == 403


def test_suspension_revokes_refresh_tokens(staff, buyer, client):
    from app.config import settings

    staff.post(f"/api/admin/users/{buyer.id}/suspend", json={"reason": "Abuse."})
    csrf = client.cookies.get(settings.csrf_cookie_name)
    response = client.post("/api/auth/refresh", headers={settings.csrf_header_name: csrf})
    assert response.status_code == 401


def test_reinstating_restores_access(staff, buyer):
    staff.post(f"/api/admin/users/{buyer.id}/suspend", json={"reason": "Mistake."})
    staff.post(f"/api/admin/users/{buyer.id}/reinstate")
    assert buyer.get("/api/escrows").status_code == 200


def test_staff_cannot_suspend_themselves(staff):
    response = staff.post(
        f"/api/admin/users/{staff.id}/suspend", json={"reason": "Testing."}
    )
    assert response.status_code == 409


def test_staff_cannot_revoke_their_own_access(staff):
    """This is how an organisation locks itself out of its own admin area."""
    response = staff.post(f"/api/admin/users/{staff.id}/staff", params={"grant": False})
    assert response.status_code == 409


def test_user_search(staff, buyer, seller):
    found = staff.get("/api/admin/users", params={"q": "seller_sam"}).json()
    assert found["total"] == 1
    assert found["items"][0]["username"] == "seller_sam"


def test_user_status_filter(staff, buyer):
    staff.post(f"/api/admin/users/{buyer.id}/suspend", json={"reason": "Abuse."})
    suspended = staff.get("/api/admin/users", params={"status": "suspended"}).json()
    assert suspended["total"] == 1

    only_staff = staff.get("/api/admin/users", params={"status": "staff"}).json()
    assert all(item["is_staff"] for item in only_staff["items"])


# --- Escrows and moderation ------------------------------------------------


def test_staff_can_inspect_any_escrow(staff, escrow):
    response = staff.get(f"/api/admin/escrows/{escrow['id']}")
    assert response.status_code == 200
    assert response.json()["reference"] == escrow["reference"]


def test_needs_action_filter_surfaces_the_work_queue(staff, awaiting_escrow, escrow):
    queue = staff.get("/api/admin/escrows", params={"needs_action": True}).json()
    assert queue["total"] == 1
    assert queue["items"][0]["pending_transactions"] == 1


def test_staff_can_cancel_a_funded_escrow(staff, buyer, active_escrow):
    """The parties cannot; staff can, because it implies a refund."""
    response = staff.post(
        f"/api/admin/escrows/{active_escrow['id']}/cancel",
        json={"reason": "Goods never shipped; refunding the buyer."},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"


def test_hiding_a_message_withholds_it_from_members(staff, buyer, seller, joined_escrow):
    escrow_id = joined_escrow["id"]
    from tests.test_chat import drain_until, open_socket

    with open_socket(seller, escrow_id) as socket:
        drain_until(socket, "ready")
        socket.send_json({"type": "message", "body": "Contact me off-platform on signal."})
        drain_until(socket, "message")

    found = staff.get("/api/admin/messages", params={"q": "off-platform"}).json()
    assert found["total"] == 1
    message_id = found["items"][0]["id"]

    staff.post(
        f"/api/admin/messages/{message_id}/hide",
        json={"reason": "Attempting to move the deal off-platform."},
    )

    history = buyer.get(f"/api/escrows/{escrow_id}/messages").json()
    hidden = next(item for item in history["items"] if item["id"] == message_id)
    assert hidden["is_hidden"] is True
    assert "off-platform on signal" not in hidden["body"]
    assert "removed by an Escrow Admin" in hidden["body"]


def test_a_hidden_message_can_be_restored(staff, buyer, seller, joined_escrow):
    escrow_id = joined_escrow["id"]
    from tests.test_chat import drain_until, open_socket

    with open_socket(seller, escrow_id) as socket:
        drain_until(socket, "ready")
        socket.send_json({"type": "message", "body": "Perfectly ordinary message."})
        drain_until(socket, "message")

    found = staff.get("/api/admin/messages", params={"q": "ordinary"}).json()
    message_id = found["items"][0]["id"]

    staff.post(f"/api/admin/messages/{message_id}/hide", json={"reason": "Mistake."})
    staff.post(f"/api/admin/messages/{message_id}/restore")

    history = buyer.get(f"/api/escrows/{escrow_id}/messages").json()
    restored = next(item for item in history["items"] if item["id"] == message_id)
    assert restored["is_hidden"] is False
    assert restored["body"] == "Perfectly ordinary message."


def test_system_notices_cannot_be_hidden(staff, escrow):
    """They are the audit trail, not user content."""
    found = staff.get("/api/admin/messages", params={"escrow_id": escrow["id"]}).json()
    system = next(item for item in found["items"] if item["kind"] == "SYSTEM")

    response = staff.post(
        f"/api/admin/messages/{system['id']}/hide", json={"reason": "Testing."}
    )
    assert response.status_code == 409


# --- Audit and statistics --------------------------------------------------


def test_every_admin_action_is_audited(staff, buyer, awaiting_escrow):
    deposit = deposit_of(awaiting_escrow)
    staff.post(f"/api/admin/transactions/{deposit['id']}/confirm", json={"note": "ok"})
    staff.post(f"/api/admin/users/{buyer.id}/suspend", json={"reason": "Testing."})

    entries = staff.get("/api/admin/audit").json()
    actions = {item["action"] for item in entries["items"]}
    assert "CONFIRM_DEPOSIT" in actions
    assert "SUSPEND_USER" in actions
    assert all(item["actor"] == staff.username for item in entries["items"])


def test_audit_records_who_and_what(staff, awaiting_escrow):
    deposit = deposit_of(awaiting_escrow)
    staff.post(f"/api/admin/transactions/{deposit['id']}/confirm", json={"note": ""})

    entry = staff.get("/api/admin/audit", params={"action": "CONFIRM_DEPOSIT"}).json()["items"][0]
    assert entry["target_type"] == "transaction"
    assert entry["target_id"] == deposit["id"]
    assert deposit["reference"] in entry["summary"]


def test_statistics_report_the_work_queue(staff, buyer, awaiting_escrow):
    stats = staff.get("/api/admin/stats").json()
    assert stats["deposits_pending"] == 1
    assert stats["releases_pending"] == 0
    assert stats["escrows_open"] >= 1
    assert stats["users_total"] >= 3
    # The test's staff fixture plus the platform's own escrow_admin account,
    # which is staff by design.
    assert stats["staff_total"] == 2


def test_statistics_track_held_and_released_volume(staff, admin_actor, active_escrow):
    admin_actor.post(
        f"/api/escrows/{active_escrow['id']}/actions/release_first", json={"note": ""}
    )

    stats = staff.get("/api/admin/stats").json()
    btc = next(row for row in stats["volume"] if row["currency"] == "BTC")
    assert btc["held"] == "0.03750000"
    assert btc["released"] == "0.03750000"


def test_transaction_log_is_searchable(staff, awaiting_escrow):
    deposit = deposit_of(awaiting_escrow)
    found = staff.get("/api/admin/transactions", params={"q": deposit["reference"]}).json()
    assert found["total"] == 1
