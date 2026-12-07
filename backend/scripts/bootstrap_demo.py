"""Create the local demo admin/key and seed through the running API.

Intended to run inside the API container after `make up`:

    docker compose exec -T api python scripts/bootstrap_demo.py

The script is idempotent for the admin account: rerunning it resets the demo
password, creates a fresh API key, and submits another seed batch.
"""

import argparse
import os
import sys
from collections.abc import Sequence

from app.db import SessionLocal
from app.models import User
from app.services.api_keys import create_api_key
from app.services.passwords import hash_password
from sqlalchemy import select

from scripts.seed_demo import main as seed_main

DEFAULT_EMAIL = "admin@example.com"
DEFAULT_PASSWORD = "triagedesk-demo-123456"
DEFAULT_COUNT = 150
MIN_PASSWORD_LENGTH = 12


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", default=os.environ.get("DEMO_ADMIN_EMAIL", DEFAULT_EMAIL))
    parser.add_argument(
        "--password", default=os.environ.get("DEMO_ADMIN_PASSWORD", DEFAULT_PASSWORD)
    )
    parser.add_argument("--name", default=os.environ.get("DEMO_ADMIN_NAME", "Demo Admin"))
    parser.add_argument(
        "--count", type=int, default=int(os.environ.get("DEMO_COUNT", DEFAULT_COUNT))
    )
    parser.add_argument("--timeout", type=float, default=240.0)
    parser.add_argument(
        "--api-url", default=os.environ.get("DEMO_API_URL", "http://localhost:8000")
    )
    return parser.parse_args(argv)


def ensure_admin(email: str, password: str, name: str) -> None:
    """Create the demo administrator or reset its password and role."""
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                email=email,
                password_hash=hash_password(password),
                display_name=name,
                role="admin",
                skills=[],
                is_active=True,
            )
            db.add(user)
        else:
            user.password_hash = hash_password(password)
            user.display_name = name
            user.role = "admin"
            user.is_active = True
        db.commit()


def create_demo_key(email: str) -> str:
    """Create a fresh API key owned by the demo admin."""
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == email))
        if admin is None:
            raise RuntimeError(f"demo admin {email} was not created")
        _key, full_key = create_api_key(db, "demo-seed", admin)
        return full_key


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    password = str(args.password)
    if len(password) < MIN_PASSWORD_LENGTH:
        print(
            f"error: DEMO_ADMIN_PASSWORD must be at least {MIN_PASSWORD_LENGTH} characters",
            file=sys.stderr,
        )
        return 2
    if args.count < 1:
        print("error: --count must be positive", file=sys.stderr)
        return 2

    email = str(args.email).strip().lower()
    ensure_admin(email, password, str(args.name))
    api_key = create_demo_key(email)

    os.environ["TRIAGEDESK_API_KEY"] = api_key
    os.environ["TRIAGEDESK_API_URL"] = str(args.api_url)
    os.environ["TRIAGEDESK_ADMIN_EMAIL"] = email
    os.environ["TRIAGEDESK_ADMIN_PASSWORD"] = password

    print(f"demo login: {email} / {password}")
    print(f"seeding {args.count} tickets through {args.api_url}")
    return seed_main(["--count", str(args.count), "--timeout", str(args.timeout)])


if __name__ == "__main__":
    raise SystemExit(main())
