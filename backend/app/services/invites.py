"""Invitation issuing, preview and accept/reject."""

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.core.timeutils import as_utc, utcnow
from app.models import ChatMessage, Escrow, EscrowInvite, EscrowMember, User
from app.models.enums import CURRENCY_LABELS, STATUS_LABELS, EscrowStatus, InviteStatus, MemberRole
from app.schemas.escrow import InviteLink, InvitePreview
from app.services import chat as chat_service
from app.services import escrows as escrow_service
from app.services.errors import Conflict, Forbidden, NotFound


def _load_invite(db: Session, token: str) -> EscrowInvite:
    invite = db.scalar(
        select(EscrowInvite)
        .where(EscrowInvite.token == token)
        .options(
            selectinload(EscrowInvite.escrow)
            .selectinload(Escrow.members)
            .selectinload(EscrowMember.user)
        )
    )
    if invite is None:
        raise NotFound("This invitation link is not valid.")
    return invite


def issue_invite(db: Session, escrow: Escrow, buyer: User) -> InviteLink:
    """Revoke any outstanding invite and mint a fresh link.

    Reissuing invalidates the old URL, which is the only way to take back a
    link that was sent to the wrong person.
    """
    member = escrow.member_for(buyer.id)
    if member is None or member.role != MemberRole.BUYER:
        raise Forbidden("Only the buyer can manage the invitation link.")
    if escrow.status != EscrowStatus.PENDING_SELLER:
        raise Conflict("This escrow already has a seller.")

    for existing in escrow.invites:
        if existing.status == InviteStatus.PENDING:
            existing.status = InviteStatus.REVOKED

    expires_at = min(
        utcnow() + timedelta(hours=settings.invite_expire_hours),
        as_utc(escrow.expires_at),
    )
    invite = EscrowInvite(
        escrow_id=escrow.id,
        token=escrow_service.generate_invite_token(),
        role=MemberRole.SELLER,
        expires_at=expires_at,
        created_by_id=buyer.id,
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)

    return InviteLink(
        token=invite.token,
        url=escrow_service.invite_url(invite.token),
        status=invite.status,
        expires_at=invite.expires_at,
    )


def _blocked_reason(invite: EscrowInvite, escrow: Escrow, user: User | None) -> str | None:
    """Why this invitation cannot be accepted, or None if it can."""
    if invite.status == InviteStatus.ACCEPTED:
        return "This invitation has already been accepted."
    if invite.status == InviteStatus.REJECTED:
        return "This invitation was declined."
    if invite.status == InviteStatus.REVOKED:
        return "This invitation link was replaced by a newer one."
    if invite.is_expired:
        return "This invitation link has expired."
    if escrow.status != EscrowStatus.PENDING_SELLER:
        return f"This escrow is {STATUS_LABELS[escrow.status]} and is no longer looking for a seller."
    if escrow.member_with_role(MemberRole.SELLER) is not None:
        return "A seller has already joined this escrow."
    if user is not None:
        member = escrow.member_for(user.id)
        if member is not None and member.role == MemberRole.BUYER:
            return "You created this escrow — send the link to the other party."
        if member is not None:
            return "You are already a member of this escrow."
    return None


def preview_invite(db: Session, token: str, user: User | None) -> InvitePreview:
    """Everything the invited user needs to decide, without joining."""
    invite = _load_invite(db, token)
    escrow = escrow_service.refresh_expiry(db, invite.escrow)

    buyer_member = escrow.member_with_role(MemberRole.BUYER)
    reason = _blocked_reason(invite, escrow, user)
    already_member = user is not None and escrow.member_for(user.id) is not None

    return InvitePreview(
        escrow_id=escrow.id,
        reference=escrow.reference,
        title=escrow.title,
        description=escrow.description,
        amount=escrow.amount,
        currency=escrow.currency,
        currency_label=CURRENCY_LABELS[escrow.currency],
        status=escrow.status,
        status_label=STATUS_LABELS[escrow.status],
        buyer=buyer_member.user.display_username if buyer_member else "Unknown",
        expires_at=escrow.expires_at,
        invite_expires_at=invite.expires_at,
        invite_status=invite.status,
        can_accept=reason is None and user is not None,
        blocked_reason=reason,
        already_member=already_member,
    )


def accept_invite(db: Session, token: str, user: User) -> tuple[Escrow, EscrowMember, ChatMessage]:
    """Claim the seller seat and move the escrow to Waiting Funding."""
    invite = _load_invite(db, token)
    escrow = escrow_service.refresh_expiry(db, invite.escrow)

    reason = _blocked_reason(invite, escrow, user)
    if reason is not None:
        raise Conflict(reason)

    member = EscrowMember(escrow_id=escrow.id, user_id=user.id, role=MemberRole.SELLER)
    db.add(member)

    invite.status = InviteStatus.ACCEPTED
    invite.responded_by_id = user.id
    invite.responded_at = utcnow()

    # A seller is now on board, so the escrow is waiting for the buyer's funds.
    escrow_service.change_status(
        db,
        escrow,
        EscrowStatus.WAITING_FUNDING,
        user,
        f"{user.display_username} joined as Seller.",
        commit=False,
    )

    notice = chat_service.post_system(
        db,
        escrow.id,
        f"{user.display_username} joined as Seller. "
        f"This escrow is now {STATUS_LABELS[EscrowStatus.WAITING_FUNDING]}.",
        commit=False,
    )
    # Flush first so the notice's `created_at` is set before the read marker.
    db.flush()
    # The seller is taken straight into the escrow and shown the full history,
    # so their read marker starts from the moment they joined.
    member.last_read_at = utcnow()

    db.commit()
    db.refresh(escrow)
    db.refresh(member)
    db.refresh(notice)
    return escrow, member, notice


def reject_invite(db: Session, token: str, user: User) -> Escrow:
    """Decline the invitation. The escrow stays open for a new link."""
    invite = _load_invite(db, token)
    escrow = escrow_service.refresh_expiry(db, invite.escrow)

    if not invite.is_open:
        raise Conflict(_blocked_reason(invite, escrow, user) or "This invitation is no longer open.")

    invite.status = InviteStatus.REJECTED
    invite.responded_by_id = user.id
    invite.responded_at = utcnow()
    db.commit()
    db.refresh(escrow)
    return escrow


def escrow_id_for_token(db: Session, token: str) -> uuid.UUID:
    return _load_invite(db, token).escrow_id
