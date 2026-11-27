"""Escrow creation, access control, the dashboard list and status transitions."""

import pytest

from tests.conftest import ESCROW_PAYLOAD


# --- Creation --------------------------------------------------------------


def test_create_escrow_sets_up_the_parties(escrow, buyer):
    assert escrow["status"] == "PENDING_SELLER"
    assert escrow["status_label"] == "Pending Seller"
    assert escrow["my_role"] == "BUYER"
    assert escrow["reference"].startswith("YG-")

    roles = {member["role"]: member["username"] for member in escrow["members"]}
    # Creator is the buyer, and the platform adds itself as the admin.
    assert roles["BUYER"] == buyer.username
    assert "ADMIN" in roles
    assert "SELLER" not in roles


def test_create_escrow_generates_an_invite_link(escrow):
    assert escrow["invite_url"]
    assert "/invite/" in escrow["invite_url"]
    token = escrow["invite_url"].rsplit("/", 1)[-1]
    assert len(token) >= 32  # 32 random bytes, URL-safe


def test_escrow_id_is_a_uuid(escrow):
    import uuid

    assert uuid.UUID(escrow["id"])


def test_amount_keeps_full_precision(buyer):
    """A float round-trip would corrupt this value."""
    payload = {**ESCROW_PAYLOAD, "amount": "0.00000001", "currency": "ETH"}
    created = buyer.post("/api/escrows", json=payload).json()
    assert created["amount"] == "0.00000001"


def test_float_amounts_are_rejected(buyer):
    """A JSON float cannot represent most amounts exactly, so it is refused."""
    response = buyer.client.post(
        "/api/escrows",
        headers={**buyer.headers, "Content-Type": "application/json"},
        content=b'{"title":"Test item","description":"","amount":0.1,'
        b'"currency":"BTC","expiration_days":7}',
    )
    assert response.status_code == 422
    assert "float" in response.json()["detail"].lower()


@pytest.mark.parametrize(
    "override,expected_fragment",
    [
        ({"amount": "0"}, "greater than zero"),
        ({"amount": "-1"}, "greater than zero"),
        ({"amount": "0.000000001"}, "decimal places"),
        ({"amount": "abc"}, "number"),
        ({"expiration_days": 5}, "Expiration period"),
        ({"currency": "DOGE"}, "currency"),
        ({"title": "ab"}, "at least 3"),
    ],
)
def test_invalid_escrow_payloads_are_rejected(buyer, override, expected_fragment):
    response = buyer.post("/api/escrows", json={**ESCROW_PAYLOAD, **override})
    assert response.status_code == 422
    assert expected_fragment.lower() in response.json()["detail"].lower()


def test_creating_an_escrow_requires_authentication(client):
    assert client.post("/api/escrows", json=ESCROW_PAYLOAD).status_code == 401


def test_references_are_unique(buyer):
    references = {
        buyer.post("/api/escrows", json=ESCROW_PAYLOAD).json()["reference"] for _ in range(5)
    }
    assert len(references) == 5


# --- Access control --------------------------------------------------------


def test_non_members_cannot_read_an_escrow(escrow, outsider):
    response = outsider.get(f"/api/escrows/{escrow['id']}")
    assert response.status_code == 403


def test_non_members_cannot_act_on_an_escrow(joined_escrow, outsider):
    response = outsider.post(
        f"/api/escrows/{joined_escrow['id']}/actions/cancel", json={"note": ""}
    )
    assert response.status_code == 403


def test_only_the_buyer_sees_the_invite_link(escrow, joined_escrow, seller, buyer):
    as_seller = seller.get(f"/api/escrows/{escrow['id']}").json()
    as_buyer = buyer.get(f"/api/escrows/{escrow['id']}").json()
    assert as_seller["invite_url"] is None
    assert as_buyer["invite_url"] is not None or as_buyer["status"] != "PENDING_SELLER"


# --- Payment workflow ------------------------------------------------------


def test_full_happy_path(buyer, seller, admin_actor, active_escrow):
    """Deposit confirmed -> admin pays 50% -> admin pays the rest -> completed."""
    escrow_id = active_escrow["id"]

    live = admin_actor.get(f"/api/escrows/{escrow_id}").json()
    assert live["status"] == "ACTIVE"
    assert live["status_label"] == "Escrow Active"
    assert "release_first" in live["available_actions"]

    first = admin_actor.post(
        f"/api/escrows/{escrow_id}/actions/release_first", json={"note": ""}
    ).json()
    assert first["status"] == "PARTIALLY_RELEASED"
    assert first["status_label"] == "50% Released"
    # Half out, half still held.
    assert first["payment"]["released"] == "0.03750000"
    assert first["payment"]["outstanding"] == "0.03750000"
    assert "release_final" in first["available_actions"]

    final = admin_actor.post(
        f"/api/escrows/{escrow_id}/actions/release_final", json={"note": ""}
    ).json()
    assert final["status"] == "COMPLETED"
    assert final["payment"]["released"] == "0.07500000"
    assert final["payment"]["outstanding"] == "0.00000000"
    # A completed escrow can still be closed by an admin.
    assert final["available_actions"] == ["close"]


def test_declaring_payment_awaits_confirmation(awaiting_escrow):
    assert awaiting_escrow["status"] == "AWAITING_CONFIRMATION"
    assert awaiting_escrow["status_label"] == "Awaiting Confirmation"
    # The buyer has nothing left to do but wait for an admin.
    assert awaiting_escrow["available_actions"] == []


def test_declaring_payment_creates_a_pending_deposit(awaiting_escrow):
    deposits = [tx for tx in awaiting_escrow["transactions"] if tx["kind"] == "DEPOSIT"]
    assert len(deposits) == 1

    deposit = deposits[0]
    assert deposit["status"] == "PENDING"
    assert deposit["amount"] == "0.07500000"  # the FULL amount, not a part
    assert deposit["reference"].startswith("TX-")
    assert deposit["address"]


def test_buyer_cannot_declare_payment_twice(buyer, awaiting_escrow):
    response = buyer.post(
        f"/api/escrows/{awaiting_escrow['id']}/actions/declare_payment", json={"note": ""}
    )
    assert response.status_code == 403


def test_wallets_are_usable_out_of_the_box(buyer, joined_escrow):
    """A fresh install ships placeholder addresses so the flow can be walked.

    A blank wallet blocks payment entirely, which reads to a buyer as "the
    address is missing" rather than "an admin has not set this up yet".
    """
    detail = buyer.get(f"/api/escrows/{joined_escrow['id']}").json()
    assert detail["instructions"]["available"] is True
    assert detail["instructions"]["address"]


def test_payment_is_refused_when_a_wallet_is_deactivated(buyer, staff, joined_escrow):
    """Turning a currency off must stop payments, not show a blank address."""
    staff.put(
        "/api/admin/wallets/BTC",
        json={"address": "", "memo": "", "network": "", "instructions": "", "is_active": False},
    )
    response = buyer.post(
        f"/api/escrows/{joined_escrow['id']}/actions/declare_payment", json={"note": ""}
    )
    assert response.status_code == 409
    assert "unavailable" in response.json()["detail"].lower()


def test_buyer_sees_payment_instructions_only_while_payment_is_due(
    buyer, seller, staff, joined_escrow, wallets
):
    waiting = buyer.get(f"/api/escrows/{joined_escrow['id']}").json()
    assert waiting["instructions"]["available"] is True
    assert waiting["instructions"]["address"]
    assert waiting["instructions"]["amount_due"] == "0.07500000"
    assert waiting["instructions"]["network"]


def test_buyer_sees_the_address_before_a_seller_joins(buyer, escrow):
    """Hiding the address entirely reads to the buyer as "the address is
    broken" — it must show from creation, just flagged not ready yet.
    """
    view = buyer.get(f"/api/escrows/{escrow['id']}").json()
    assert view["status"] == "PENDING_SELLER"
    assert view["instructions"]["available"] is True
    assert view["instructions"]["address"]
    assert view["instructions"]["ready_to_pay"] is False


def test_ready_to_pay_flips_once_the_seller_joins(buyer, joined_escrow):
    view = buyer.get(f"/api/escrows/{joined_escrow['id']}").json()
    assert view["instructions"]["ready_to_pay"] is True


def test_seller_never_sees_the_payment_address(seller, awaiting_escrow):
    """Only the buyer pays, so only the buyer is shown where to pay."""
    view = seller.get(f"/api/escrows/{awaiting_escrow['id']}").json()
    assert view["instructions"] is None


def test_instructions_disappear_once_funded(buyer, active_escrow):
    """An address shown after payment is how people pay twice."""
    view = buyer.get(f"/api/escrows/{active_escrow['id']}").json()
    assert view["instructions"] is None


def test_cannot_release_before_the_deposit_is_confirmed(admin_actor, awaiting_escrow):
    response = admin_actor.post(
        f"/api/escrows/{awaiting_escrow['id']}/actions/release_first", json={"note": ""}
    )
    assert response.status_code == 403


def test_cannot_release_the_final_half_first(admin_actor, active_escrow):
    response = admin_actor.post(
        f"/api/escrows/{active_escrow['id']}/actions/release_final", json={"note": ""}
    )
    assert response.status_code == 403


def test_the_trading_parties_cannot_release_the_funds(buyer, seller, active_escrow):
    """The platform makes every payout, so only an admin records one."""
    for actor in (buyer, seller):
        response = actor.post(
            f"/api/escrows/{active_escrow['id']}/actions/release_first", json={"note": ""}
        )
        assert response.status_code == 403


def test_the_trading_parties_cannot_close_an_escrow(buyer, seller, active_escrow):
    for actor in (buyer, seller):
        response = actor.post(
            f"/api/escrows/{active_escrow['id']}/actions/close", json={"note": ""}
        )
        assert response.status_code == 403


def test_a_release_is_recorded_as_already_sent(admin_actor, active_escrow):
    """The admin transfers first and records after, so there is nothing left
    to review — unlike a deposit, which is a claim by the buyer."""
    released = admin_actor.post(
        f"/api/escrows/{active_escrow['id']}/actions/release_first", json={"note": ""}
    ).json()
    release = next(tx for tx in released["transactions"] if tx["kind"] == "RELEASE")
    assert release["status"] == "CONFIRMED"
    assert release["reviewed_by"] == admin_actor.username


def test_admin_can_close_a_completed_escrow(admin_actor, active_escrow):
    escrow_id = active_escrow["id"]
    admin_actor.post(f"/api/escrows/{escrow_id}/actions/release_first", json={"note": ""})
    completed = admin_actor.post(
        f"/api/escrows/{escrow_id}/actions/release_final", json={"note": ""}
    ).json()
    assert completed["status"] == "COMPLETED"

    closed = admin_actor.post(
        f"/api/escrows/{escrow_id}/actions/close", json={"note": "Filed."}
    ).json()
    assert closed["status"] == "CLOSED"
    assert closed["available_actions"] == []


def test_admin_can_close_at_any_stage(admin_actor, escrow):
    closed = admin_actor.post(
        f"/api/escrows/{escrow['id']}/actions/close", json={"note": ""}
    ).json()
    assert closed["status"] == "CLOSED"


def test_seller_cannot_declare_the_buyers_payment(seller, joined_escrow, wallets):
    response = seller.post(
        f"/api/escrows/{joined_escrow['id']}/actions/declare_payment", json={"note": ""}
    )
    assert response.status_code == 403





def test_odd_amounts_split_without_losing_a_satoshi(buyer, seller, staff, admin_actor, wallets):
    """The halves must add back up to exactly the original amount."""
    created = buyer.post(
        "/api/escrows",
        json={**ESCROW_PAYLOAD, "amount": "0.00000003", "title": "Three satoshi test"},
    ).json()
    token = created["invite_url"].rsplit("/", 1)[-1]
    seller.post(f"/api/invites/{token}/accept")
    buyer.post(f"/api/escrows/{created['id']}/actions/declare_payment", json={"note": ""})

    detail = buyer.get(f"/api/escrows/{created['id']}").json()
    deposit = next(tx for tx in detail["transactions"] if tx["kind"] == "DEPOSIT")
    staff.post(f"/api/admin/transactions/{deposit['id']}/confirm", json={"note": ""})

    first = admin_actor.post(
        f"/api/escrows/{created['id']}/actions/release_first", json={"note": ""}
    ).json()
    final = admin_actor.post(
        f"/api/escrows/{created['id']}/actions/release_final", json={"note": ""}
    ).json()

    releases = [tx for tx in final["transactions"] if tx["kind"] == "RELEASE"]
    from decimal import Decimal

    assert sum(Decimal(tx["amount"]) for tx in releases) == Decimal("0.00000003")
    # Rounding goes to the final half, never creating money.
    assert first["payment"]["released"] == "0.00000001"
    assert final["payment"]["released"] == "0.00000003"
    assert final["payment"]["outstanding"] == "0.00000000"


def test_history_records_every_transition(admin_actor, active_escrow):
    escrow_id = active_escrow["id"]
    admin_actor.post(f"/api/escrows/{escrow_id}/actions/release_first", json={"note": ""})
    detail = admin_actor.post(
        f"/api/escrows/{escrow_id}/actions/release_final", json={"note": ""}
    ).json()

    transitions = [(event["from_status"], event["to_status"]) for event in detail["history"]]
    assert transitions == [
        (None, "PENDING_SELLER"),
        ("PENDING_SELLER", "WAITING_FUNDING"),
        ("WAITING_FUNDING", "AWAITING_CONFIRMATION"),
        ("AWAITING_CONFIRMATION", "ACTIVE"),
        ("ACTIVE", "PARTIALLY_RELEASED"),
        ("PARTIALLY_RELEASED", "COMPLETED"),
    ]


def test_closed_escrows_cannot_change_again(buyer, admin_actor, joined_escrow, wallets):
    escrow_id = joined_escrow["id"]
    admin_actor.post(f"/api/escrows/{escrow_id}/actions/close", json={"note": ""})

    response = buyer.post(
        f"/api/escrows/{escrow_id}/actions/declare_payment", json={"note": ""}
    )
    assert response.status_code == 403


def test_the_trading_parties_have_no_cancel_action(buyer, seller, joined_escrow):
    """Ending an escrow is an administrator decision at every stage."""
    detail = buyer.get(f"/api/escrows/{joined_escrow['id']}").json()
    assert "cancel" not in detail["available_actions"]
    assert "close" not in detail["available_actions"]


def test_unknown_action_is_rejected(buyer, joined_escrow):
    response = buyer.post(
        f"/api/escrows/{joined_escrow['id']}/actions/teleport", json={"note": ""}
    )
    assert response.status_code in (403, 409)


# --- Expiry ----------------------------------------------------------------


def test_escrow_expires_once_its_deadline_passes(buyer, escrow, db_factory):
    from datetime import timedelta

    from app.core.timeutils import utcnow
    from app.models import Escrow

    db = db_factory()
    row = db.get(Escrow, __import__("uuid").UUID(escrow["id"]))
    row.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    db.close()

    detail = buyer.get(f"/api/escrows/{escrow['id']}").json()
    assert detail["status"] == "EXPIRED"
    assert detail["available_actions"] == []


# --- Dashboard listing -----------------------------------------------------


def test_list_returns_only_my_escrows(buyer, outsider, escrow):
    assert buyer.get("/api/escrows").json()["total"] == 1
    assert outsider.get("/api/escrows").json()["total"] == 0


def test_pagination(buyer):
    for index in range(7):
        buyer.post("/api/escrows", json={**ESCROW_PAYLOAD, "title": f"Item number {index}"})

    first = buyer.get("/api/escrows", params={"page": 1, "page_size": 3}).json()
    assert first["total"] == 7
    assert first["pages"] == 3
    assert len(first["items"]) == 3

    last = buyer.get("/api/escrows", params={"page": 3, "page_size": 3}).json()
    assert len(last["items"]) == 1

    # Pages must not overlap.
    seen = {item["id"] for item in first["items"]} | {item["id"] for item in last["items"]}
    assert len(seen) == 4


def test_search_matches_title_description_and_reference(buyer, escrow):
    buyer.post(
        "/api/escrows",
        json={
            **ESCROW_PAYLOAD,
            "title": "Completely different thing",
            "description": "Nothing in common with the other listing.",
        },
    )

    by_title = buyer.get("/api/escrows", params={"q": "synth"}).json()
    assert by_title["total"] == 1

    by_description = buyer.get("/api/escrows", params={"q": "Juno"}).json()
    assert by_description["total"] == 1

    by_reference = buyer.get("/api/escrows", params={"q": escrow["reference"]}).json()
    assert by_reference["total"] == 1

    assert buyer.get("/api/escrows", params={"q": "nothingmatches"}).json()["total"] == 0


def test_tab_filters(buyer, seller, staff, admin_actor, active_escrow):
    escrow_id = active_escrow["id"]
    # A second escrow that gets closed.
    other = buyer.post("/api/escrows", json={**ESCROW_PAYLOAD, "title": "To be closed"}).json()
    admin_actor.post(f"/api/escrows/{other['id']}/actions/close", json={"note": ""})

    admin_actor.post(f"/api/escrows/{escrow_id}/actions/release_first", json={"note": ""})
    admin_actor.post(f"/api/escrows/{escrow_id}/actions/release_final", json={"note": ""})

    assert buyer.get("/api/escrows", params={"tab": "all"}).json()["total"] == 2
    assert buyer.get("/api/escrows", params={"tab": "completed"}).json()["total"] == 1
    assert buyer.get("/api/escrows", params={"tab": "cancelled"}).json()["total"] == 1
    assert buyer.get("/api/escrows", params={"tab": "pending"}).json()["total"] == 0


def test_status_and_currency_filters(buyer):
    buyer.post("/api/escrows", json={**ESCROW_PAYLOAD, "currency": "USDC", "amount": "500"})

    btc = buyer.get("/api/escrows", params={"currency": "BTC"}).json()
    usdc = buyer.get("/api/escrows", params={"currency": "USDC"}).json()
    assert btc["total"] == 0 or all(item["currency"] == "BTC" for item in btc["items"])
    assert usdc["total"] == 1

    pending = buyer.get("/api/escrows", params={"status": "PENDING_SELLER"}).json()
    assert all(item["status"] == "PENDING_SELLER" for item in pending["items"])


def test_role_filter_separates_buying_from_selling(buyer, seller, joined_escrow):
    as_buyer = seller.get("/api/escrows", params={"role": "BUYER"}).json()
    as_seller = seller.get("/api/escrows", params={"role": "SELLER"}).json()
    assert as_buyer["total"] == 0
    assert as_seller["total"] == 1


def test_counterparty_is_shown_from_each_side(buyer, seller, joined_escrow):
    buyer_row = buyer.get("/api/escrows").json()["items"][0]
    seller_row = seller.get("/api/escrows").json()["items"][0]
    assert buyer_row["counterparty"] == seller.username
    assert seller_row["counterparty"] == buyer.username
