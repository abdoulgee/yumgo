"""The manual crypto payment workflow.

No blockchain is involved. The sequence is:

    1. Buyer is shown the platform's receiving address for the currency.
    2. Buyer sends the FULL amount and declares it  -> Awaiting Confirmation
    3. An admin checks the chain by hand and confirms -> Escrow Active
    4. Buyer receives the goods, releases the first 50% -> 50% Released
    5. Buyer releases the final 50%                     -> Completed

Each release creates a PENDING transaction that an admin marks as sent once
they have actually paid the seller out. The escrow status reflects the buyer's
instruction; the transaction ledger reflects what the platform has actually
done about it. Those are different facts and are stored separately on purpose.
"""

import secrets
import uuid
from decimal import ROUND_DOWN, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.sanitize import clean_address, clean_line
from app.core.timeutils import utcnow
from app.models import Escrow, EscrowTransaction, PlatformWallet, User
from app.models.enums import (
    CURRENCY_LABELS,
    CURRENCY_NETWORKS,
    RELEASE_SPLIT,
    Currency,
    EscrowStatus,
    MemberRole,
    ReleaseStage,
    TransactionKind,
    TransactionStatus,
)
from app.services.errors import Conflict, Forbidden, NotFound

REFERENCE_ALPHABET = "ACDEFGHJKLMNPQRTUVWXY34789"

#: Amounts are quantised to 8 decimal places, matching the storage column.
QUANTUM = Decimal("0.00000001")


def generate_reference(db: Session) -> str:
    for _ in range(10):
        body = "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(6))
        reference = f"TX-{body}"
        if db.scalar(select(EscrowTransaction.id).where(
            EscrowTransaction.reference == reference
        )) is None:
            return reference
    raise Conflict("Could not allocate a transaction reference. Please try again.")


# ---------------------------------------------------------------------------
# Wallets
# ---------------------------------------------------------------------------


#: Placeholder receiving addresses, seeded so the payment flow works out of
#: the box. They are format-valid but belong to nobody — replace every one in
#: Admin -> Wallet settings before taking real money.
PLACEHOLDER_ADDRESSES: dict[Currency, str] = {
    Currency.BTC: "bc1qyumgoplaceholderaddressreplaceme00000",
    Currency.ETH: "0xYumgoPlaceholderAddressReplaceMe00000000",
    Currency.USDT_TRC20: "TYumgoPlaceholderAddressReplaceMe00000",
    Currency.USDT_ERC20: "0xYumgoPlaceholderUsdtAddressReplaceMe0000",
    Currency.USDC: "0xYumgoPlaceholderUsdcAddressReplaceMe0000",
}

PLACEHOLDER_NOTE = (
    "Placeholder address - replace it in Admin > Wallet settings before "
    "accepting real payments."
)


def ensure_wallets(db: Session) -> None:
    """Seed one wallet row per currency.

    Seeded active with a placeholder address so a fresh install can be walked
    end to end. A blank inactive wallet blocks payment entirely, which reads
    to a buyer as "the address is missing" rather than "an admin has not
    configured this yet".
    """
    existing = set(db.scalars(select(PlatformWallet.currency)).all())
    created = False
    for currency in Currency:
        if currency in existing:
            continue
        db.add(
            PlatformWallet(
                currency=currency,
                address=PLACEHOLDER_ADDRESSES[currency],
                network=CURRENCY_NETWORKS[currency],
                instructions=PLACEHOLDER_NOTE,
                is_active=True,
            )
        )
        created = True
    if created:
        db.commit()


def is_placeholder(wallet: PlatformWallet) -> bool:
    """Whether this is still the seeded address rather than a real one."""
    return wallet.address == PLACEHOLDER_ADDRESSES.get(wallet.currency)


def list_wallets(db: Session) -> list[PlatformWallet]:
    ensure_wallets(db)
    wallets = db.scalars(select(PlatformWallet)).all()
    order = list(Currency)
    return sorted(wallets, key=lambda wallet: order.index(wallet.currency))


def get_wallet(db: Session, currency: Currency) -> PlatformWallet | None:
    return db.get(PlatformWallet, currency)


def update_wallet(
    db: Session,
    currency: Currency,
    *,
    address: str,
    memo: str,
    network: str,
    instructions: str,
    is_active: bool,
    actor: User,
) -> PlatformWallet:
    wallet = get_wallet(db, currency)
    if wallet is None:
        wallet = PlatformWallet(currency=currency)
        db.add(wallet)

    cleaned_address = clean_address(address)
    if is_active and not cleaned_address:
        raise Conflict("Set an address before marking this wallet active.")

    wallet.address = cleaned_address
    wallet.memo = clean_line(memo)[:120]
    wallet.network = clean_line(network)[:64] or CURRENCY_NETWORKS[currency]
    wallet.instructions = clean_line(instructions)[:2000]
    wallet.is_active = is_active
    wallet.updated_by_id = actor.id
    wallet.updated_at = utcnow()

    db.commit()
    db.refresh(wallet)
    return wallet


# ---------------------------------------------------------------------------
# Amounts
# ---------------------------------------------------------------------------


def first_half(amount: Decimal) -> Decimal:
    """Half, rounded down, so the two halves can never exceed the total."""
    return (amount * RELEASE_SPLIT).quantize(QUANTUM, rounding=ROUND_DOWN)


def final_half(amount: Decimal) -> Decimal:
    """Whatever is left. Absorbs the rounding remainder of an odd amount."""
    return amount - first_half(amount)


def outstanding(escrow: Escrow) -> Decimal:
    return escrow.amount - escrow.released_amount


def payment_plan(escrow: Escrow) -> dict:
    """The numbers shown to the buyer, so the UI never has to compute money."""
    return {
        "total": escrow.amount,
        "released": escrow.released_amount,
        "outstanding": outstanding(escrow),
        "first_half": first_half(escrow.amount),
        "final_half": final_half(escrow.amount),
    }


# ---------------------------------------------------------------------------
# Buyer actions
# ---------------------------------------------------------------------------


def declare_deposit(
    db: Session, escrow: Escrow, buyer: User, *, tx_hash: str = "", note: str = ""
) -> EscrowTransaction:
    """Buyer states they have sent the full amount. Creates a PENDING deposit."""
    wallet = get_wallet(db, escrow.currency)
    if wallet is None or not wallet.is_usable:
        raise Conflict(
            "Payments in this currency are temporarily unavailable. "
            "Please contact support before sending anything."
        )

    # Guard against a double declaration creating two deposits to review.
    already = db.scalar(
        select(EscrowTransaction).where(
            EscrowTransaction.escrow_id == escrow.id,
            EscrowTransaction.kind == TransactionKind.DEPOSIT,
            EscrowTransaction.status == TransactionStatus.PENDING,
        )
    )
    if already is not None:
        raise Conflict("A deposit is already awaiting confirmation for this escrow.")

    transaction = EscrowTransaction(
        reference=generate_reference(db),
        escrow_id=escrow.id,
        kind=TransactionKind.DEPOSIT,
        stage=ReleaseStage.FULL,
        status=TransactionStatus.PENDING,
        amount=escrow.amount,
        currency=escrow.currency,
        address=wallet.address,
        tx_hash=clean_address(tx_hash) if tx_hash else "",
        requested_by_id=buyer.id,
        note=clean_line(note)[:500],
    )
    db.add(transaction)
    return transaction


def record_release(
    db: Session, escrow: Escrow, admin: User, stage: ReleaseStage, *, note: str = ""
) -> EscrowTransaction:
    """Record a payout an admin has already sent to the seller.

    The admin transfers the funds first and then records it here, so the entry
    is confirmed on creation — there is nobody left to review it. That is the
    opposite of a deposit, which is a claim by the buyer that still needs
    checking.
    """
    amount = (
        first_half(escrow.amount)
        if stage == ReleaseStage.FIRST_HALF
        else escrow.amount - escrow.released_amount
    )

    transaction = EscrowTransaction(
        reference=generate_reference(db),
        escrow_id=escrow.id,
        kind=TransactionKind.RELEASE,
        stage=stage,
        status=TransactionStatus.CONFIRMED,
        amount=amount,
        currency=escrow.currency,
        requested_by_id=admin.id,
        reviewed_by_id=admin.id,
        reviewed_at=utcnow(),
        note=clean_line(note)[:500],
    )
    db.add(transaction)

    escrow.released_amount = escrow.released_amount + amount
    return transaction


# ---------------------------------------------------------------------------
# Admin review
# ---------------------------------------------------------------------------


def get_transaction(db: Session, transaction_id: uuid.UUID) -> EscrowTransaction:
    transaction = db.get(EscrowTransaction, transaction_id)
    if transaction is None:
        raise NotFound("Transaction not found.")
    return transaction


def confirm_transaction(
    db: Session,
    transaction: EscrowTransaction,
    admin: User,
    *,
    tx_hash: str = "",
    address: str = "",
    note: str = "",
) -> EscrowTransaction:
    """Mark a declared movement as verified by a human."""
    if transaction.status != TransactionStatus.PENDING:
        raise Conflict(
            f"This transaction was already {transaction.status.value.lower()}."
        )

    transaction.status = TransactionStatus.CONFIRMED
    transaction.reviewed_by_id = admin.id
    transaction.reviewed_at = utcnow()
    transaction.review_note = clean_line(note)[:500]
    if tx_hash:
        transaction.tx_hash = clean_address(tx_hash)
    if address:
        transaction.address = clean_address(address)
    return transaction


def reject_transaction(
    db: Session, transaction: EscrowTransaction, admin: User, *, reason: str
) -> EscrowTransaction:
    """The funds did not arrive, or were not sent. Reverses a release."""
    if transaction.status != TransactionStatus.PENDING:
        raise Conflict(f"This transaction was already {transaction.status.value.lower()}.")

    cleaned = clean_line(reason)[:500]
    if not cleaned:
        raise Conflict("Give a reason when rejecting a transaction.")

    transaction.status = TransactionStatus.REJECTED
    transaction.reviewed_by_id = admin.id
    transaction.reviewed_at = utcnow()
    transaction.review_note = cleaned

    # A rejected release never happened, so the escrow's released total has to
    # be wound back or the remaining balance would be understated.
    if transaction.kind == TransactionKind.RELEASE:
        escrow = transaction.escrow
        escrow.released_amount = max(Decimal("0"), escrow.released_amount - transaction.amount)
    return transaction


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------


def list_for_escrow(db: Session, escrow_id: uuid.UUID) -> list[EscrowTransaction]:
    return list(
        db.scalars(
            select(EscrowTransaction)
            .where(EscrowTransaction.escrow_id == escrow_id)
            .order_by(EscrowTransaction.created_at.asc())
        ).all()
    )


def pending_count(db: Session) -> int:
    return db.scalar(
        select(func.count(EscrowTransaction.id)).where(
            EscrowTransaction.status == TransactionStatus.PENDING
        )
    ) or 0


def payment_instructions(db: Session, escrow: Escrow, role: MemberRole) -> dict | None:
    """What the buyer needs in order to pay.

    Returned only to the buyer. Shown from the moment the escrow is created
    (PENDING_SELLER), before any seller has joined, flagged `ready_to_pay:
    False` with a "do not send yet" warning — hiding the address entirely
    reads to users as "the address is broken". `declare_payment` is still
    refused before a seller joins (see available_actions), so this early
    visibility can't be used to pay into an empty escrow.
    """
    if role != MemberRole.BUYER:
        return None
    if escrow.status not in {
        EscrowStatus.PENDING_SELLER,
        EscrowStatus.WAITING_FUNDING,
        EscrowStatus.AWAITING_CONFIRMATION,
    }:
        return None

    wallet = get_wallet(db, escrow.currency)
    usable = wallet is not None and wallet.is_usable

    return {
        "currency": escrow.currency.value,
        "currency_label": CURRENCY_LABELS[escrow.currency],
        "network": (wallet.network if wallet else "") or CURRENCY_NETWORKS[escrow.currency],
        "address": wallet.address if usable else "",
        "memo": wallet.memo if usable else "",
        "extra_instructions": wallet.instructions if usable else "",
        "available": usable,
        "amount_due": escrow.amount,
        "ready_to_pay": escrow.status != EscrowStatus.PENDING_SELLER,
        "awaiting_confirmation": escrow.status == EscrowStatus.AWAITING_CONFIRMATION,
    }
