"""Operational commands.

    python -m app.cli seed-admin [--password ...]
    python -m app.cli grant-staff <username>
    python -m app.cli revoke-staff <username>
    python -m app.cli list-staff
    python -m app.cli set-wallet <CURRENCY> <ADDRESS> [--memo ...] [--activate]
    python -m app.cli purge-tokens
"""

import argparse
import secrets
import sys

from sqlalchemy import select

from app.config import settings
from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.models import User
from app.models.enums import Currency
from app.services import auth as auth_service
from app.services import payments as payment_service


def _session():
    Base.metadata.create_all(bind=engine)
    return SessionLocal()


def _find(db, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username.strip().lower()))


def seed_admin(args) -> int:
    """Create or promote the first staff account.

    Deliberately a command rather than something that happens on boot: an
    administrator account that appears by itself, with a password from an
    environment file, is a back door with a friendly name.
    """
    db = _session()
    try:
        username = (args.username or settings.seed_admin_username).strip()
        email = (args.email or settings.seed_admin_email).strip().lower()

        existing = _find(db, username)
        if existing is not None:
            if existing.is_staff:
                print(f"'{username}' already exists and is already staff.")
                return 0
            existing.is_staff = True
            db.commit()
            print(f"Granted staff access to the existing account '{username}'.")
            return 0

        password = args.password
        generated = False
        if not password:
            password = secrets.token_urlsafe(18)
            generated = True

        if len(password) < 12:
            print("Refusing to create a staff account with a password under 12 characters.")
            return 1

        user = User(
            username=username.lower(),
            display_username=username,
            email=email,
            hashed_password=hash_password(password),
            is_staff=True,
        )
        db.add(user)
        db.commit()

        payment_service.ensure_wallets(db)

        print(f"Created staff account '{username}' <{email}>.")
        if generated:
            # Printed once, never stored. If it is lost, run the command again
            # against a fresh username rather than trying to recover it.
            print(f"Generated password: {password}")
            print("Store this now — it is not recoverable.")
        print("\nNext: sign in and set the receiving wallet addresses under Admin > Settings.")
        return 0
    finally:
        db.close()


def grant_staff(args) -> int:
    db = _session()
    try:
        user = _find(db, args.username)
        if user is None:
            print(f"No such user: {args.username}")
            return 1
        user.is_staff = True
        db.commit()
        print(f"'{user.display_username}' is now staff.")
        return 0
    finally:
        db.close()


def revoke_staff(args) -> int:
    db = _session()
    try:
        user = _find(db, args.username)
        if user is None:
            print(f"No such user: {args.username}")
            return 1
        remaining = db.scalar(
            select(User).where(User.is_staff.is_(True), User.id != user.id)
        )
        if remaining is None:
            print("Refusing to remove the last staff account — you would lock yourself out.")
            return 1
        user.is_staff = False
        db.commit()
        print(f"'{user.display_username}' is no longer staff.")
        return 0
    finally:
        db.close()


def list_staff(args) -> int:
    db = _session()
    try:
        staff = db.scalars(select(User).where(User.is_staff.is_(True))).all()
        if not staff:
            print("No staff accounts. Run: python -m app.cli seed-admin")
            return 0
        for user in staff:
            state = "active" if user.is_active else "SUSPENDED"
            print(f"  {user.display_username:<20} {user.email:<32} {state}")
        return 0
    finally:
        db.close()


def set_wallet(args) -> int:
    db = _session()
    try:
        staff = db.scalar(select(User).where(User.is_staff.is_(True)))
        if staff is None:
            print("Create a staff account first: python -m app.cli seed-admin")
            return 1
        try:
            currency = Currency(args.currency.upper())
        except ValueError:
            print(f"Unknown currency. Choose one of: {', '.join(c.value for c in Currency)}")
            return 1

        wallet = payment_service.update_wallet(
            db,
            currency,
            address=args.address,
            memo=args.memo or "",
            network=args.network or "",
            instructions=args.instructions or "",
            is_active=args.activate,
            actor=staff,
        )
        print(
            f"{currency.value}: {wallet.address} "
            f"({'active' if wallet.is_active else 'inactive'})"
        )
        return 0
    finally:
        db.close()


def purge_tokens(args) -> int:
    db = _session()
    try:
        print(f"Removed {auth_service.purge_expired(db)} expired refresh token(s).")
        return 0
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli", description="Yumgo operations")
    sub = parser.add_subparsers(dest="command", required=True)

    seed = sub.add_parser("seed-admin", help="Create or promote the first staff account")
    seed.add_argument("--username")
    seed.add_argument("--email")
    seed.add_argument("--password", help="Omit to generate one and print it once")
    seed.set_defaults(func=seed_admin)

    grant = sub.add_parser("grant-staff", help="Give an existing user staff access")
    grant.add_argument("username")
    grant.set_defaults(func=grant_staff)

    revoke = sub.add_parser("revoke-staff", help="Remove staff access")
    revoke.add_argument("username")
    revoke.set_defaults(func=revoke_staff)

    sub.add_parser("list-staff", help="List staff accounts").set_defaults(func=list_staff)

    wallet = sub.add_parser("set-wallet", help="Set a receiving address")
    wallet.add_argument("currency")
    wallet.add_argument("address")
    wallet.add_argument("--memo")
    wallet.add_argument("--network")
    wallet.add_argument("--instructions")
    wallet.add_argument("--activate", action="store_true")
    wallet.set_defaults(func=set_wallet)

    sub.add_parser("purge-tokens", help="Delete expired refresh tokens").set_defaults(
        func=purge_tokens
    )

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
