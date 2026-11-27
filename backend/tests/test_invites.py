"""The invitation flow: preview, accept, reject, revoke and expiry."""

from tests.conftest import ESCROW_PAYLOAD


# --- Preview ---------------------------------------------------------------


def test_preview_is_readable_without_logging_in(client, escrow, invite_token):
    """The invited person must see what they are joining before signing up."""
    response = client.get(f"/api/invites/{invite_token}")
    assert response.status_code == 200

    preview = response.json()
    assert preview["title"] == ESCROW_PAYLOAD["title"]
    assert preview["amount"] == "0.07500000"
    assert preview["buyer"] == "buyer_bea"
    # ...but a guest cannot accept it.
    assert preview["can_accept"] is False


def test_preview_lets_a_signed_in_stranger_accept(seller, invite_token):
    preview = seller.get(f"/api/invites/{invite_token}").json()
    assert preview["can_accept"] is True
    assert preview["blocked_reason"] is None


def test_buyer_cannot_accept_their_own_invite(buyer, invite_token):
    preview = buyer.get(f"/api/invites/{invite_token}").json()
    assert preview["can_accept"] is False
    assert "created this escrow" in preview["blocked_reason"]

    response = buyer.post(f"/api/invites/{invite_token}/accept")
    assert response.status_code == 409


def test_unknown_token_is_not_found(client):
    assert client.get("/api/invites/" + "x" * 40).status_code == 404


# --- Accepting -------------------------------------------------------------


def test_accepting_makes_the_seller_a_member(joined_escrow, seller):
    assert joined_escrow["status"] == "WAITING_FUNDING"
    assert joined_escrow["my_role"] == "SELLER"

    roles = {member["role"] for member in joined_escrow["members"]}
    assert roles == {"BUYER", "SELLER", "ADMIN"}


def test_all_three_roles_are_labelled(joined_escrow):
    labels = {member["role"]: member["role_label"] for member in joined_escrow["members"]}
    assert labels == {"BUYER": "Buyer", "SELLER": "Seller", "ADMIN": "Escrow Admin"}


def test_accepting_grants_access_to_the_escrow(seller, joined_escrow):
    response = seller.get(f"/api/escrows/{joined_escrow['id']}")
    assert response.status_code == 200


def test_an_invite_cannot_be_accepted_twice(client, seller, outsider, joined_escrow, invite_token):
    response = outsider.post(f"/api/invites/{invite_token}/accept")
    assert response.status_code == 409
    assert "already" in response.json()["detail"].lower()


def test_accepting_requires_authentication(client, invite_token):
    assert client.post(f"/api/invites/{invite_token}/accept").status_code == 401


# --- Rejecting -------------------------------------------------------------


def test_rejecting_leaves_the_escrow_open(seller, buyer, escrow, invite_token):
    response = seller.post(f"/api/invites/{invite_token}/reject")
    assert response.status_code == 200

    detail = buyer.get(f"/api/escrows/{escrow['id']}").json()
    assert detail["status"] == "PENDING_SELLER"
    assert detail["invite_status"] == "REJECTED"


def test_a_rejected_invite_cannot_then_be_accepted(seller, invite_token):
    seller.post(f"/api/invites/{invite_token}/reject")
    response = seller.post(f"/api/invites/{invite_token}/accept")
    assert response.status_code == 409
    assert "declined" in response.json()["detail"].lower()


# --- Reissuing -------------------------------------------------------------


def test_reissuing_revokes_the_previous_link(buyer, seller, escrow, invite_token):
    fresh = buyer.post(f"/api/escrows/{escrow['id']}/invite").json()
    new_token = fresh["url"].rsplit("/", 1)[-1]
    assert new_token != invite_token

    # The old link is dead...
    stale = seller.post(f"/api/invites/{invite_token}/accept")
    assert stale.status_code == 409
    assert "replaced" in stale.json()["detail"].lower()

    # ...and the new one works.
    assert seller.post(f"/api/invites/{new_token}/accept").status_code == 200


def test_only_the_buyer_can_reissue(seller, outsider, escrow):
    assert outsider.post(f"/api/escrows/{escrow['id']}/invite").status_code == 403


def test_cannot_reissue_once_a_seller_joined(buyer, joined_escrow):
    response = buyer.post(f"/api/escrows/{joined_escrow['id']}/invite")
    assert response.status_code == 409


# --- Expiry ----------------------------------------------------------------


def test_an_expired_invite_cannot_be_accepted(seller, escrow, invite_token, db_factory):
    import uuid
    from datetime import timedelta

    from app.core.timeutils import utcnow
    from app.models import EscrowInvite
    from sqlalchemy import select

    db = db_factory()
    invite = db.scalar(select(EscrowInvite).where(EscrowInvite.token == invite_token))
    invite.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    db.close()

    response = seller.post(f"/api/invites/{invite_token}/accept")
    assert response.status_code == 409
    assert "expired" in response.json()["detail"].lower()


def test_invite_is_dead_once_the_escrow_is_closed(
    admin_actor, seller, escrow, invite_token
):
    """Only an admin can end an escrow, and doing so must kill its invite."""
    admin_actor.post(f"/api/escrows/{escrow['id']}/actions/close", json={"note": ""})

    response = seller.post(f"/api/invites/{invite_token}/accept")
    assert response.status_code == 409
