"""Password hashing, JWTs, and the random tokens used for email verification and
password resets. Kept separate from app/deps.py (which wires these into FastAPI
dependencies) so the cryptography itself has no framework dependency and can be
unit tested directly.
"""

import secrets
from datetime import UTC, datetime, timedelta

import jwt
from passlib.context import CryptContext

from app.config import Settings

# bcrypt, as asked for - `deprecated="auto"` means if the hashing scheme ever
# changes (it won't here, there's only one), passlib would flag old hashes for
# a rehash on next successful login rather than force a mass migration.
_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

_JWT_ALGORITHM = "HS256"

# The cookie the JWT lives in. Named after what it holds, not "session" or "jwt" -
# app/deps.py reads it, app/routers/auth.py sets/clears it; both import this one
# constant rather than each spelling the string out.
ACCESS_TOKEN_COOKIE = "access_token"


def hash_password(password: str) -> str:
    return _pwd_context.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return _pwd_context.verify(password, hashed)


def create_access_token(user_id: int, settings: Settings) -> str:
    """A JWT good for `settings.jwt_expiry_days`. `sub` is the user id as a string -
    the JWT spec requires `sub` to be a string, not an int."""
    expires_at = datetime.now(UTC) + timedelta(days=settings.jwt_expiry_days)
    payload = {"sub": str(user_id), "exp": expires_at}
    return jwt.encode(payload, settings.secret_key, algorithm=_JWT_ALGORITHM)


class InvalidToken(Exception):
    """The JWT was missing, malformed, expired, or signed with a different secret.
    One exception type so callers (just app/deps.py) don't need to know PyJWT's
    exception hierarchy - same shape as OpenLibraryError/CloudinaryNotConfigured
    elsewhere in this app."""


def decode_access_token(token: str, settings: Settings) -> int:
    """Return the user id encoded in a valid access token, or raise InvalidToken."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[_JWT_ALGORITHM])
        return int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise InvalidToken from exc


def generate_token() -> str:
    """A random, unguessable token for email verification / password reset links.

    `secrets.token_urlsafe` (not `random`) for the same reason invite codes use
    `secrets.choice` (see routers/groups.py): this is the only thing standing
    between a link and someone else's account, so it must not be predictable.
    32 bytes -> 43 URL-safe characters, far beyond brute-forcing range.
    """
    return secrets.token_urlsafe(32)
