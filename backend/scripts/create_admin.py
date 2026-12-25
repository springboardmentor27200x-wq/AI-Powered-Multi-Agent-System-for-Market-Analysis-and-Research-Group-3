"""Controlled Administrator Initialization CLI.

Creates or promotes an authorized ADMIN user securely without hardcoding credentials.
Usage:
    python -m backend.scripts.create_admin --email admin@example.com --name "Platform Administrator"
"""

import argparse
import datetime
import getpass
import os
import sys
from backend.app.db.session import SessionLocal
from backend.app.db import models
from backend.app.services.auth_service import auth_service


def main():
    parser = argparse.ArgumentParser(description="Create or promote an EquityLens Administrator account.")
    parser.add_argument("--email", required=False, help="Administrator email address")
    parser.add_argument("--name", required=False, help="Administrator full name")
    args = parser.parse_args()

    email = (args.email or os.environ.get("ADMIN_BOOTSTRAP_EMAIL") or input("Admin Email: ")).strip().lower()
    if not email or "@" not in email:
        print("Error: Valid email address is required.")
        sys.exit(1)

    full_name = (args.name or os.environ.get("ADMIN_BOOTSTRAP_NAME") or input("Full Name: ")).strip()
    if len(full_name) < 2:
        print("Error: Full name must be at least 2 characters.")
        sys.exit(1)

    password = os.environ.get("ADMIN_BOOTSTRAP_PASSWORD")
    if not password:
        password = getpass.getpass("Admin Password (min 8 chars): ")
        confirm = getpass.getpass("Confirm Password: ")
        if password != confirm:
            print("Error: Passwords do not match.")
            sys.exit(1)

    pw_err = auth_service.validate_password_strength(password, email=email, full_name=full_name)
    if pw_err:
        print(f"Error: {pw_err}")
        sys.exit(1)

    db = SessionLocal()
    try:
        existing = db.query(models.User).filter(models.User.email == email).first()
        now = datetime.datetime.now(datetime.timezone.utc)
        if existing:
            existing.role = "ADMIN"
            existing.is_active = True
            existing.full_name = full_name
            existing.password_hash = auth_service.hash_password(password)
            existing.updated_at = now
            db.commit()
            print(f"Promoted and updated existing user ID={existing.id} ({email}) to ADMIN role.")
        else:
            user = models.User(
                full_name=full_name,
                email=email,
                password_hash=auth_service.hash_password(password),
                role="ADMIN",
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            print(f"Created new ADMIN account ID={user.id} ({email}).")
    finally:
        db.close()


if __name__ == "__main__":
    main()
