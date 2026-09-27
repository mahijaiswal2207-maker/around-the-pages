"""Unit tests for app/security.py - no HTTP, no database, just the primitives
routers/auth.py and app/deps.py are built on."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.config import Settings
from app.security import (
    InvalidToken,
    create_access_token,
    decode_access_token,
    generate_token,
    hash_password,
    verify_password,
)


def _settings(**overrides) -> Settings:
    return Settings(secret_key="a-test-secret-at-least-32-bytes-long", **overrides)


# --- password hashing ---------------------------------------------------------


def test_hash_password_verifies_correctly():
    hashed = hash_password("correct horse battery staple")
    assert verify_password("correct horse battery staple", hashed) is True
    assert verify_password("wrong password", hashed) is False


def test_hash_password_is_salted_and_never_stores_the_plaintext():
    h1 = hash_password("same password")
    h2 = hash_password("same password")
    assert h1 != h2  # different salts -> different hashes for the same input
    assert "same password" not in h1
    # Both still verify against the one plaintext they were made from.
    assert verify_password("same password", h1)
    assert verify_password("same password", h2)


def test_hash_password_handles_a_72_byte_password_without_raising():
    # bcrypt's own limit (see requirements.txt's bcrypt==4.0.1 pin note) - the
    # schema layer rejects anything longer before it gets here (see
    # schemas/auth.py's RegisterIn.password), but this module shouldn't blow up
    # even right at the boundary.
    long_password = "a" * 72
    hashed = hash_password(long_password)
    assert verify_password(long_password, hashed)


# --- JWTs -----------------------------------------------------------------


def test_create_and_decode_access_token_round_trips():
    settings = _settings()
    token = create_access_token(42, settings)
    assert decode_access_token(token, settings) == 42


def test_decode_rejects_a_token_signed_with_a_different_secret():
    token = create_access_token(1, Settings(secret_key="a" * 32))
    with pytest.raises(InvalidToken):
        decode_access_token(token, Settings(secret_key="b" * 32))


def test_decode_rejects_an_expired_token():
    settings = _settings()
    # Crafted directly with PyJWT rather than via create_access_token, which
    # only ever mints tokens that expire in the future - this is the one case
    # that has to reach into the token's own exp claim to construct.
    expired = jwt.encode(
        {"sub": "1", "exp": datetime.now(UTC) - timedelta(seconds=1)}, settings.secret_key, algorithm="HS256"
    )
    with pytest.raises(InvalidToken):
        decode_access_token(expired, settings)


def test_decode_rejects_garbage():
    with pytest.raises(InvalidToken):
        decode_access_token("not-a-jwt-at-all", _settings())


def test_decode_rejects_a_token_with_no_sub_claim():
    settings = _settings()
    # A structurally valid, correctly-signed JWT that just doesn't carry what
    # decode_access_token needs - e.g. if some other issuer's token secret ever
    # collided, or a hand-crafted forgery got the signature right but the
    # payload shape wrong.
    token = jwt.encode({"exp": datetime.now(UTC) + timedelta(days=1)}, settings.secret_key, algorithm="HS256")
    with pytest.raises(InvalidToken):
        decode_access_token(token, settings)


# --- random tokens (email verification / password reset links) -------------


def test_generate_token_is_long_and_random():
    tokens = {generate_token() for _ in range(100)}
    assert len(tokens) == 100  # no collisions in 100 draws
    assert all(len(t) >= 32 for t in tokens)
