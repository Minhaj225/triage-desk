"""Create (or with --update, reset) a TriageDesk administrator."""

import argparse
import getpass
import os
import sys
from collections.abc import Sequence

from app.db import SessionLocal
from app.models import User
from app.services.passwords import hash_password
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select

MIN_PASSWORD_LENGTH = 12


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", default=os.environ.get("ADMIN_EMAIL"))
    parser.add_argument("--password", default=os.environ.get("ADMIN_PASSWORD"))
    parser.add_argument("--name", default=os.environ.get("ADMIN_NAME"))
    parser.add_argument(
        "--update",
        action="store_true",
        help="Reset an existing user's password and promote them to an active admin",
    )
    return parser.parse_args(argv)


def normalise_email(value: str) -> str:
    return validate_email(value, check_deliverability=False).normalized.lower()


def resolve_password(value: str | None) -> str:
    if value is None:
        value = getpass.getpass("Admin password: ")
        if value != getpass.getpass("Confirm password: "):
            raise ValueError("passwords do not match")
    if len(value) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"password must be at least {MIN_PASSWORD_LENGTH} characters")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.email:
        print("--email or ADMIN_EMAIL is required", file=sys.stderr)
        return 2
    try:
        email = normalise_email(args.email)
        password = resolve_password(args.password)
    except (EmailNotValidError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is not None:
            if not args.update:
                print(
                    f"error: user {email} already exists; pass --update to reset "
                    "the password and promote them to admin",
                    file=sys.stderr,
                )
                return 1
            user.password_hash = hash_password(password)
            user.role = "admin"
            user.is_active = True
            if args.name:
                user.display_name = args.name
            db.commit()
            db.refresh(user)
            print(f"Updated admin user {email} ({user.id})")
            return 0

        user = User(
            email=email,
            password_hash=hash_password(password),
            display_name=args.name or "Administrator",
            role="admin",
            skills=[],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        print(f"Created admin user {email} ({user.id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
