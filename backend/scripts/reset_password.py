"""Set a user's password from the command line - the admin-side recovery path
while email features are off (EMAIL_FEATURES_ENABLED, see app/config.py), when
there is no emailed reset link to send anyone.

    cd backend
    python -m scripts.reset_password someone@example.com              # prompts (recommended)
    python -m scripts.reset_password someone@example.com 'new-password'

Hashes with the app's own hash_password and applies the app's own rules (email
trimmed + lowercased, password 8-72 characters - schemas/auth.py), so the result is
exactly what registering or the reset route would have stored. Uses whatever
DATABASE_URL the app does (backend/.env, or the environment), so run it from
backend/ against the database you mean. It only updates an account that already
exists; it never creates one.

Passing the password as an argument leaves it in your shell history and visible in
`ps` while the command runs - leaving it off makes the script prompt for it
instead, without echoing.

Exit status: 0 updated, 1 no account with that email, 2 invalid email/password.
Note that this does not sign anyone out: sessions are stateless JWTs with nothing
server-side to revoke, so a session that was already open keeps working until its
cookie expires (JWT_EXPIRY_DAYS) - the same limitation as an emailed reset.
"""

import argparse
import getpass
import sys
from pathlib import Path

# Runnable as `python scripts/reset_password.py` too, not just `python -m
# scripts.reset_password`: a plain file run puts scripts/ (not backend/) on
# sys.path, where `import app` would fail.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic import TypeAdapter, ValidationError  # noqa: E402
from sqlalchemy import delete, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models import PasswordResetToken, User  # noqa: E402
from app.schemas.auth import NewPassword, NormalizedEmail  # noqa: E402
from app.security import hash_password  # noqa: E402


def set_password(db: Session, email: str, new_password: str) -> User | None:
    """Update the account's password. None if there's no account with that email.
    Also drops any outstanding emailed reset link for it, so a link issued before
    this can't be used to overwrite what was just set."""
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        return None
    user.hashed_password = hash_password(new_password)
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    db.commit()
    return user


def _prompt_for_password() -> str:
    first = getpass.getpass("New password: ")
    if getpass.getpass("Confirm new password: ") != first:
        raise SystemExit("Passwords don't match - nothing was changed.")
    return first


def main(argv: list[str] | None = None, session_factory=SessionLocal) -> int:
    parser = argparse.ArgumentParser(description="Set a user's password (admin recovery while email reset is off).")
    parser.add_argument("email", help="the account's email address (case doesn't matter)")
    parser.add_argument("password", nargs="?", help="the new password; omit to be prompted (keeps it out of shell history)")
    args = parser.parse_args(argv)

    password = args.password if args.password is not None else _prompt_for_password()
    try:
        email = TypeAdapter(NormalizedEmail).validate_python(args.email)
        TypeAdapter(NewPassword).validate_python(password)
    except ValidationError as exc:
        # Only the message - never echo the password back.
        print("Invalid input: " + "; ".join(e["msg"] for e in exc.errors()), file=sys.stderr)
        return 2

    with session_factory() as db:
        user = set_password(db, email, password)
    if user is None:
        print(f"No account with the email {email}. Nothing was changed.", file=sys.stderr)
        return 1
    print(f"Password updated for {user.email} (\"{user.name}\").")
    return 0


if __name__ == "__main__":
    sys.exit(main())
