"""Domain enumerations shared by the models, schemas and services."""

from decimal import Decimal
from enum import Enum


class Currency(str, Enum):
    BTC = "BTC"
    ETH = "ETH"
    USDT_TRC20 = "USDT_TRC20"
    USDT_ERC20 = "USDT_ERC20"
    USDC = "USDC"


#: Labels shown to users. The stored value stays machine-readable.
CURRENCY_LABELS: dict[Currency, str] = {
    Currency.BTC: "BTC",
    Currency.ETH: "ETH",
    Currency.USDT_TRC20: "USDT (TRC20)",
    Currency.USDT_ERC20: "USDT (ERC20)",
    Currency.USDC: "USDC",
}

#: The chain each currency settles on. Sending USDT on the wrong network is
#: the single most common way people lose funds, so the network is shown
#: everywhere an address is.
CURRENCY_NETWORKS: dict[Currency, str] = {
    Currency.BTC: "Bitcoin",
    Currency.ETH: "Ethereum (ERC20)",
    Currency.USDT_TRC20: "Tron (TRC20)",
    Currency.USDT_ERC20: "Ethereum (ERC20)",
    Currency.USDC: "Ethereum (ERC20)",
}


class EscrowStatus(str, Enum):
    PENDING_SELLER = "PENDING_SELLER"
    WAITING_FUNDING = "WAITING_FUNDING"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    ACTIVE = "ACTIVE"
    PARTIALLY_RELEASED = "PARTIALLY_RELEASED"
    COMPLETED = "COMPLETED"
    #: Finalised by an admin. Reachable from anywhere, including COMPLETED,
    #: so a finished escrow can still be formally closed and archived.
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


STATUS_LABELS: dict[EscrowStatus, str] = {
    EscrowStatus.PENDING_SELLER: "Pending Seller",
    EscrowStatus.WAITING_FUNDING: "Waiting Funding",
    EscrowStatus.AWAITING_CONFIRMATION: "Awaiting Confirmation",
    EscrowStatus.ACTIVE: "Escrow Active",
    EscrowStatus.PARTIALLY_RELEASED: "50% Released",
    EscrowStatus.COMPLETED: "Completed",
    EscrowStatus.CLOSED: "Closed",
    EscrowStatus.CANCELLED: "Cancelled",
    EscrowStatus.EXPIRED: "Expired",
}

#: Statuses that can never change again.
TERMINAL_STATUSES = frozenset(
    {
        EscrowStatus.COMPLETED,
        EscrowStatus.CLOSED,
        EscrowStatus.CANCELLED,
        EscrowStatus.EXPIRED,
    }
)

#: Terminal states an admin can still act on. A completed escrow is finished
#: but not yet filed away, so closing it remains available.
CLOSEABLE_STATUSES = frozenset(
    {EscrowStatus.CLOSED, EscrowStatus.CANCELLED, EscrowStatus.EXPIRED}
)

#: Statuses that still count as "in flight" for the dashboard's Pending tab.
OPEN_STATUSES = frozenset(
    {
        EscrowStatus.PENDING_SELLER,
        EscrowStatus.WAITING_FUNDING,
        EscrowStatus.AWAITING_CONFIRMATION,
        EscrowStatus.ACTIVE,
        EscrowStatus.PARTIALLY_RELEASED,
    }
)

#: Statuses where the platform is holding the buyer's money. Once funded, an
#: escrow can no longer simply expire — a human has to resolve it.
FUNDED_STATUSES = frozenset({EscrowStatus.ACTIVE, EscrowStatus.PARTIALLY_RELEASED})


class MemberRole(str, Enum):
    BUYER = "BUYER"
    SELLER = "SELLER"
    ADMIN = "ADMIN"


ROLE_LABELS: dict[MemberRole, str] = {
    MemberRole.BUYER: "Buyer",
    MemberRole.SELLER: "Seller",
    MemberRole.ADMIN: "Escrow Admin",
}


class InviteStatus(str, Enum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    REVOKED = "REVOKED"


class MessageKind(str, Enum):
    TEXT = "TEXT"
    IMAGE = "IMAGE"
    SYSTEM = "SYSTEM"


# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------


class TransactionKind(str, Enum):
    DEPOSIT = "DEPOSIT"
    RELEASE = "RELEASE"
    REFUND = "REFUND"


TRANSACTION_KIND_LABELS: dict[TransactionKind, str] = {
    TransactionKind.DEPOSIT: "Deposit",
    TransactionKind.RELEASE: "Release",
    TransactionKind.REFUND: "Refund",
}


class TransactionStatus(str, Enum):
    #: Declared by a user, not yet verified by an admin.
    PENDING = "PENDING"
    #: An admin has verified the funds actually moved.
    CONFIRMED = "CONFIRMED"
    #: An admin checked and the funds did not arrive / were not sent.
    REJECTED = "REJECTED"


TRANSACTION_STATUS_LABELS: dict[TransactionStatus, str] = {
    TransactionStatus.PENDING: "Pending review",
    TransactionStatus.CONFIRMED: "Confirmed",
    TransactionStatus.REJECTED: "Rejected",
}


class ReleaseStage(str, Enum):
    """Which half of the escrowed amount a release covers."""

    FULL = "FULL"
    FIRST_HALF = "FIRST_HALF"
    FINAL_HALF = "FINAL_HALF"


RELEASE_STAGE_LABELS: dict[ReleaseStage, str] = {
    ReleaseStage.FULL: "Full amount",
    ReleaseStage.FIRST_HALF: "First 50%",
    ReleaseStage.FINAL_HALF: "Final 50%",
}

#: Funds are released in two equal halves.
RELEASE_SPLIT = Decimal("0.5")


# ---------------------------------------------------------------------------
# Notifications and moderation
# ---------------------------------------------------------------------------


class NotificationKind(str, Enum):
    ESCROW_STATUS = "ESCROW_STATUS"
    PAYMENT = "PAYMENT"
    INVITE = "INVITE"
    MODERATION = "MODERATION"
    SYSTEM = "SYSTEM"


class AuditAction(str, Enum):
    """Every admin action that changes state is recorded as one of these."""

    CONFIRM_DEPOSIT = "CONFIRM_DEPOSIT"
    REJECT_DEPOSIT = "REJECT_DEPOSIT"
    CONFIRM_RELEASE = "CONFIRM_RELEASE"
    REJECT_RELEASE = "REJECT_RELEASE"
    CANCEL_ESCROW = "CANCEL_ESCROW"
    UPDATE_WALLET = "UPDATE_WALLET"
    HIDE_MESSAGE = "HIDE_MESSAGE"
    RESTORE_MESSAGE = "RESTORE_MESSAGE"
    SUSPEND_USER = "SUSPEND_USER"
    REINSTATE_USER = "REINSTATE_USER"
    GRANT_STAFF = "GRANT_STAFF"
    REVOKE_STAFF = "REVOKE_STAFF"


AUDIT_ACTION_LABELS: dict[AuditAction, str] = {
    AuditAction.CONFIRM_DEPOSIT: "Confirmed deposit",
    AuditAction.REJECT_DEPOSIT: "Rejected deposit",
    AuditAction.CONFIRM_RELEASE: "Confirmed release",
    AuditAction.REJECT_RELEASE: "Rejected release",
    AuditAction.CANCEL_ESCROW: "Cancelled escrow",
    AuditAction.UPDATE_WALLET: "Updated wallet address",
    AuditAction.HIDE_MESSAGE: "Hid chat message",
    AuditAction.RESTORE_MESSAGE: "Restored chat message",
    AuditAction.SUSPEND_USER: "Suspended user",
    AuditAction.REINSTATE_USER: "Reinstated user",
    AuditAction.GRANT_STAFF: "Granted staff access",
    AuditAction.REVOKE_STAFF: "Revoked staff access",
}


#: Allowed expiration periods, in days.
EXPIRATION_CHOICES: tuple[int, ...] = (1, 3, 7, 14, 30)
