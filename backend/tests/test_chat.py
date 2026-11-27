"""Chat: persistence, history, images, receipts and the WebSocket protocol."""

import time

import pytest

from tests.conftest import PNG_BYTES


def ticket_for(actor, escrow_id) -> str:
    response = actor.post(f"/api/escrows/{escrow_id}/chat/ticket")
    assert response.status_code == 200, response.text
    return response.json()["ticket"]


def open_socket(actor, escrow_id):
    ticket = ticket_for(actor, escrow_id)
    return actor.client.websocket_connect(f"/api/ws/escrows/{escrow_id}?ticket={ticket}")


def drain_until(socket, wanted, limit=10):
    """Read frames until one of the wanted type arrives."""
    for _ in range(limit):
        frame = socket.receive_json()
        if frame["type"] == wanted:
            return frame
    raise AssertionError(f"No {wanted!r} frame received")


# --- History ---------------------------------------------------------------


def test_creating_an_escrow_posts_a_system_message(buyer, escrow):
    history = buyer.get(f"/api/escrows/{escrow['id']}/messages").json()
    assert history["items"], "expected an opening system message"

    first = history["items"][0]
    assert first["kind"] == "SYSTEM"
    assert escrow["reference"] in first["body"]
    assert first["sender"] is None


def test_seller_loads_previous_messages_on_joining(buyer, seller, escrow, invite_token):
    """Everything said before the seller arrived must be visible to them."""
    buyer_socket = open_socket(buyer, escrow["id"])
    with buyer_socket as socket:
        drain_until(socket, "ready")
        socket.send_json({"type": "message", "body": "Sending the details shortly."})
        drain_until(socket, "message")

    seller.post(f"/api/invites/{invite_token}/accept")

    history = seller.get(f"/api/escrows/{escrow['id']}/messages").json()
    bodies = [item["body"] for item in history["items"]]
    assert "Sending the details shortly." in bodies


def test_history_is_oldest_first_and_paginates_backwards(buyer, escrow):
    escrow_id = escrow["id"]
    with open_socket(buyer, escrow_id) as socket:
        drain_until(socket, "ready")
        for index in range(6):
            socket.send_json({"type": "message", "body": f"message {index}"})
            drain_until(socket, "message")

    page = buyer.get(f"/api/escrows/{escrow_id}/messages", params={"limit": 3}).json()
    assert len(page["items"]) == 3
    assert page["has_more"] is True
    # Newest page, in reading order.
    assert [item["body"] for item in page["items"]] == ["message 3", "message 4", "message 5"]

    older = buyer.get(
        f"/api/escrows/{escrow_id}/messages",
        params={"limit": 3, "before": page["items"][0]["created_at"]},
    ).json()
    assert [item["body"] for item in older["items"]] == ["message 0", "message 1", "message 2"]


def test_non_members_cannot_read_the_chat(escrow, outsider):
    assert outsider.get(f"/api/escrows/{escrow['id']}/messages").status_code == 403


# --- WebSocket protocol ----------------------------------------------------


def test_socket_requires_a_valid_ticket(buyer, escrow):
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect) as info:
        with buyer.client.websocket_connect(
            f"/api/ws/escrows/{escrow['id']}?ticket={'x' * 40}"
        ) as socket:
            socket.receive_json()
    assert info.value.code == 4401


def test_a_ticket_for_one_escrow_does_not_open_another(buyer, escrow):
    """Tickets are scoped, so a valid ticket cannot be replayed elsewhere."""
    from starlette.websockets import WebSocketDisconnect

    other = buyer.post(
        "/api/escrows",
        json={
            "title": "Second escrow",
            "description": "",
            "amount": "1",
            "currency": "USDC",
            "expiration_days": 1,
        },
    ).json()

    ticket = ticket_for(buyer, escrow["id"])
    with pytest.raises(WebSocketDisconnect) as info:
        with buyer.client.websocket_connect(
            f"/api/ws/escrows/{other['id']}?ticket={ticket}"
        ) as socket:
            socket.receive_json()
    assert info.value.code == 4401


def test_non_members_cannot_get_a_ticket(escrow, outsider):
    assert outsider.post(f"/api/escrows/{escrow['id']}/chat/ticket").status_code == 403


def test_ready_frame_carries_identity_and_presence(buyer, escrow):
    with open_socket(buyer, escrow["id"]) as socket:
        ready = drain_until(socket, "ready")

    assert ready["you"]["username"] == buyer.username
    assert ready["you"]["role"] == "BUYER"
    assert ready["you"]["role_label"] == "Buyer"
    assert any(person["username"] == buyer.username for person in ready["online"])


def test_messages_reach_the_other_party_live(buyer, seller, joined_escrow):
    escrow_id = joined_escrow["id"]

    with open_socket(buyer, escrow_id) as buyer_socket:
        drain_until(buyer_socket, "ready")

        with open_socket(seller, escrow_id) as seller_socket:
            drain_until(seller_socket, "ready")
            # The buyer is told the seller came online.
            presence = drain_until(buyer_socket, "presence")
            assert len(presence["online"]) == 2

            seller_socket.send_json({"type": "message", "body": "On my way with the goods."})

            received = drain_until(buyer_socket, "message")["message"]
            assert received["body"] == "On my way with the goods."
            assert received["sender"] == seller.username
            assert received["sender_role"] == "SELLER"
            assert received["sender_role_label"] == "Seller"


def test_messages_are_persisted(buyer, escrow):
    with open_socket(buyer, escrow["id"]) as socket:
        drain_until(socket, "ready")
        socket.send_json({"type": "message", "body": "Written to the database."})
        drain_until(socket, "message")

    # A completely fresh HTTP read sees it.
    bodies = [
        item["body"] for item in buyer.get(f"/api/escrows/{escrow['id']}/messages").json()["items"]
    ]
    assert "Written to the database." in bodies


def test_empty_and_oversized_messages_are_refused(buyer, escrow):
    with open_socket(buyer, escrow["id"]) as socket:
        drain_until(socket, "ready")

        socket.send_json({"type": "message", "body": "   "})
        assert "empty" in drain_until(socket, "error")["detail"].lower()

        socket.send_json({"type": "message", "body": "x" * 5000})
        assert "too long" in drain_until(socket, "error")["detail"].lower()


def test_typing_indicator_is_relayed_but_not_stored(buyer, seller, joined_escrow):
    escrow_id = joined_escrow["id"]

    with open_socket(buyer, escrow_id) as buyer_socket:
        drain_until(buyer_socket, "ready")
        with open_socket(seller, escrow_id) as seller_socket:
            drain_until(seller_socket, "ready")
            seller_socket.send_json({"type": "typing", "is_typing": True})

            typing = drain_until(buyer_socket, "typing")
            assert typing["username"] == seller.username
            assert typing["role_label"] == "Seller"
            assert typing["is_typing"] is True

    # Nothing was written to the transcript.
    kinds = {
        item["kind"] for item in buyer.get(f"/api/escrows/{escrow_id}/messages").json()["items"]
    }
    assert kinds <= {"SYSTEM"}


def test_ping_gets_a_pong(buyer, escrow):
    with open_socket(buyer, escrow["id"]) as socket:
        drain_until(socket, "ready")
        socket.send_json({"type": "ping"})
        assert drain_until(socket, "pong")["type"] == "pong"


def test_presence_updates_when_someone_leaves(buyer, seller, joined_escrow):
    """Joining is announced to the room; leaving removes you from it.

    The join half is asserted on the wire. The leave half is asserted against
    the hub's own state instead: after the socket closes there is no longer a
    reader guaranteed to be waiting, so blocking on a frame here races the
    teardown and can hang rather than fail.
    """
    import uuid

    from app.core.realtime import manager

    escrow_id = joined_escrow["id"]
    room = uuid.UUID(escrow_id)

    with open_socket(buyer, escrow_id) as buyer_socket:
        drain_until(buyer_socket, "ready")

        with open_socket(seller, escrow_id) as seller_socket:
            drain_until(seller_socket, "ready")
            assert len(drain_until(buyer_socket, "presence")["online"]) == 2

        # Seller's socket closed on leaving the block.
        deadline = time.monotonic() + 5
        while manager.is_online(room, seller.id) and time.monotonic() < deadline:
            time.sleep(0.05)

        assert not manager.is_online(room, seller.id)
        assert manager.is_online(room, buyer.id)
        assert [person["username"] for person in manager.online(room)] == [buyer.username]


# --- Read receipts ---------------------------------------------------------


def test_read_receipts_are_broadcast(buyer, seller, joined_escrow):
    escrow_id = joined_escrow["id"]

    with open_socket(buyer, escrow_id) as buyer_socket:
        drain_until(buyer_socket, "ready")
        with open_socket(seller, escrow_id) as seller_socket:
            drain_until(seller_socket, "ready")
            seller_socket.send_json({"type": "read"})

            receipt = drain_until(buyer_socket, "read")
            assert receipt["username"] == seller.username
            assert receipt["role"] == "SELLER"
            assert receipt["last_read_at"]


def test_unread_count_tracks_the_other_side(buyer, seller, joined_escrow):
    escrow_id = joined_escrow["id"]

    with open_socket(seller, escrow_id) as socket:
        drain_until(socket, "ready")
        socket.send_json({"type": "message", "body": "Question about delivery."})
        drain_until(socket, "message")

    before = buyer.get(f"/api/escrows/{escrow_id}").json()
    assert before["unread_count"] >= 1

    buyer.post(f"/api/escrows/{escrow_id}/read")
    after = buyer.get(f"/api/escrows/{escrow_id}").json()
    assert after["unread_count"] == 0


def test_your_own_messages_are_never_unread(buyer, escrow):
    with open_socket(buyer, escrow["id"]) as socket:
        drain_until(socket, "ready")
        socket.send_json({"type": "message", "body": "Talking to myself."})
        drain_until(socket, "message")

    buyer.post(f"/api/escrows/{escrow['id']}/read")
    detail = buyer.get(f"/api/escrows/{escrow['id']}").json()
    assert detail["unread_count"] == 0


# --- Images ----------------------------------------------------------------


def test_image_upload_creates_a_message(buyer, escrow):
    response = buyer.post(
        f"/api/escrows/{escrow['id']}/messages/image",
        files={"file": ("proof.png", PNG_BYTES, "image/png")},
        data={"caption": "Proof of postage"},
    )
    assert response.status_code == 201, response.text

    message = response.json()
    assert message["kind"] == "IMAGE"
    assert message["body"] == "Proof of postage"
    assert message["attachment_mime"] == "image/png"
    assert message["attachment_url"].endswith("/attachment")


def test_uploaded_image_can_be_fetched_by_a_member(buyer, seller, joined_escrow):
    escrow_id = joined_escrow["id"]
    message = buyer.post(
        f"/api/escrows/{escrow_id}/messages/image",
        files={"file": ("proof.png", PNG_BYTES, "image/png")},
    ).json()

    response = seller.get(message["attachment_url"])
    assert response.status_code == 200
    assert response.content == PNG_BYTES
    assert response.headers["x-content-type-options"] == "nosniff"


def test_attachments_are_not_public(buyer, outsider, escrow):
    message = buyer.post(
        f"/api/escrows/{escrow['id']}/messages/image",
        files={"file": ("proof.png", PNG_BYTES, "image/png")},
    ).json()

    assert outsider.get(message["attachment_url"]).status_code == 403
    assert buyer.client.get(message["attachment_url"]).status_code == 401


def test_non_images_are_rejected_even_with_an_image_content_type(buyer, escrow):
    """The declared type is attacker-controlled; the bytes decide."""
    payload = b"<html><script>alert('xss')</script></html>"
    response = buyer.post(
        f"/api/escrows/{escrow['id']}/messages/image",
        files={"file": ("evil.png", payload, "image/png")},
    )
    assert response.status_code == 400
    assert "png" in response.json()["detail"].lower()


def test_oversized_images_are_rejected(buyer, escrow, monkeypatch):
    monkeypatch.setattr("app.config.settings.max_upload_bytes", 100)
    response = buyer.post(
        f"/api/escrows/{escrow['id']}/messages/image",
        files={"file": ("big.png", PNG_BYTES + b"0" * 500, "image/png")},
    )
    assert response.status_code == 400
    assert "smaller" in response.json()["detail"].lower()


def test_image_upload_requires_membership(escrow, outsider):
    response = outsider.post(
        f"/api/escrows/{escrow['id']}/messages/image",
        files={"file": ("proof.png", PNG_BYTES, "image/png")},
    )
    assert response.status_code == 403


def test_creating_an_escrow_leaves_no_unread_for_the_buyer(buyer, escrow):
    """The opening notice is not an unread badge on your own escrow."""
    row = buyer.get("/api/escrows").json()["items"][0]
    assert row["unread_count"] == 0


def test_joining_leaves_no_unread_for_the_seller(seller, joined_escrow):
    """The seller is shown the full history on joining, so it counts as read."""
    row = seller.get("/api/escrows").json()["items"][0]
    assert row["unread_count"] == 0


def test_the_other_party_does_see_an_unread_badge(buyer, seller, joined_escrow):
    """...but a message from the counterparty must still be flagged."""
    escrow_id = joined_escrow["id"]
    with open_socket(seller, escrow_id) as socket:
        drain_until(socket, "ready")
        socket.send_json({"type": "message", "body": "Anything else you need?"})
        drain_until(socket, "message")

    row = next(
        item for item in buyer.get("/api/escrows").json()["items"] if item["id"] == escrow_id
    )
    # Two: the "seller joined" notice, which the buyer genuinely has not seen,
    # plus the seller's message.
    assert row["unread_count"] == 2


def test_your_own_status_change_is_not_unread_to_you(admin_actor, active_escrow):
    """You caused the notice, so it should not badge your own dashboard."""
    escrow_id = active_escrow["id"]
    admin_actor.post(f"/api/escrows/{escrow_id}/actions/release_first", json={"note": ""})

    row = next(
        item
        for item in admin_actor.get("/api/escrows").json()["items"]
        if item["id"] == escrow_id
    )
    assert row["unread_count"] == 0


def test_the_trading_parties_do_see_the_status_change(seller, buyer, admin_actor, active_escrow):
    """A payout is news to both sides, so both get an unread badge."""
    escrow_id = active_escrow["id"]
    admin_actor.post(f"/api/escrows/{escrow_id}/actions/release_first", json={"note": ""})

    for actor in (buyer, seller):
        row = next(
            item for item in actor.get("/api/escrows").json()["items"] if item["id"] == escrow_id
        )
        assert row["unread_count"] >= 1
