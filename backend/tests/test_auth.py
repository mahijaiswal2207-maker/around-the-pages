"""Registration, email verification, login/logout, and password reset - the
whole account lifecycle in app/routers/auth.py, plus the identity that every
other router in this app now derives from the cookie it sets (app/deps.py).
"""

from datetime import UTC, datetime, timedelta

import jwt as pyjwt
from sqlalchemy import text

from app.config import Settings
from app.security import ACCESS_TOKEN_COOKIE
from app.schemas.auth import SECURITY_QUESTIONS
from tests.conftest import Club, read_password_reset_token, read_verification_token

PASSWORD = "correct horse battery staple"


def _register(client, email="ann@example.com", password=PASSWORD, name="Ann"):
    return client.post(
        "/auth/register",
        json={
            "email": email,
            "password": password,
            "name": name,
            "security_question": SECURITY_QUESTIONS[0],
            "security_answer": "the same test answer",
        },
    )


def _login(client, email="ann@example.com", password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


# --- register -----------------------------------------------------------------


def test_register_creates_an_unverified_account(client, engine):
    r = _register(client)
    assert r.status_code == 201
    assert r.json()["email"] == "ann@example.com"
    # No session cookie: registering never logs you in (see RegisterOut's
    # docstring) - there's nothing to verify a password against a login attempt
    # would be pointless for, but there's also no way to be signed in yet.
    assert ACCESS_TOKEN_COOKIE not in client.cookies

    # A real, usable verification token exists for it.
    assert read_verification_token(engine, "ann@example.com")

    # And it genuinely can't log in yet.
    login = _login(client)
    assert login.status_code == 403
    assert "verify" in login.json()["detail"].lower()


def test_register_rejects_a_duplicate_email(client):
    assert _register(client).status_code == 201
    dupe = _register(client, name="Someone Else")
    assert dupe.status_code == 409
    assert "already exists" in dupe.json()["detail"].lower()


def test_register_email_is_case_insensitive_for_the_duplicate_check(client):
    assert _register(client, email="Ann@Example.com").status_code == 201
    assert _register(client, email="ann@example.com").status_code == 409


def test_register_validation(client):
    assert _register(client, email="not-an-email").status_code == 422
    assert _register(client, password="short").status_code == 422  # < 8 chars
    assert _register(client, name="   ").status_code == 422  # blank after collapsing whitespace


# --- verify-email ---------------------------------------------------------


def test_verify_email_with_a_valid_token(client, engine):
    _register(client)
    token = read_verification_token(engine, "ann@example.com")

    r = client.post("/auth/verify-email", json={"token": token})
    assert r.status_code == 200

    assert _login(client).status_code == 200  # can log in now


def test_verify_email_rejects_an_unknown_token(client):
    r = client.post("/auth/verify-email", json={"token": "not-a-real-token"})
    assert r.status_code == 400


def test_verify_email_rejects_an_expired_token(client, engine):
    _register(client)
    token = read_verification_token(engine, "ann@example.com")
    _expire_token(engine, "email_verification_tokens", token)

    r = client.post("/auth/verify-email", json={"token": token})
    assert r.status_code == 400
    assert _login(client).status_code == 403  # still unverified


def test_verify_email_token_cannot_be_reused(client, engine):
    _register(client)
    token = read_verification_token(engine, "ann@example.com")
    assert client.post("/auth/verify-email", json={"token": token}).status_code == 200
    again = client.post("/auth/verify-email", json={"token": token})
    assert again.status_code == 400


# --- resend-verification ---------------------------------------------------


def test_resend_verification_issues_a_new_token_for_an_unverified_account(client, engine):
    _register(client)
    first_token = read_verification_token(engine, "ann@example.com")

    r = client.post("/auth/resend-verification", json={"email": "ann@example.com"})
    assert r.status_code == 200

    second_token = read_verification_token(engine, "ann@example.com")
    assert second_token != first_token
    # The old token was invalidated, not just superseded.
    assert client.post("/auth/verify-email", json={"token": first_token}).status_code == 400
    assert client.post("/auth/verify-email", json={"token": second_token}).status_code == 200


def test_resend_verification_gives_the_same_response_for_unknown_or_already_verified_email(client, engine):
    _register(client)
    token = read_verification_token(engine, "ann@example.com")
    client.post("/auth/verify-email", json={"token": token})  # now verified

    already_verified = client.post("/auth/resend-verification", json={"email": "ann@example.com"})
    unknown = client.post("/auth/resend-verification", json={"email": "nobody@example.com"})
    assert already_verified.status_code == unknown.status_code == 200
    # Identical wording too - distinguishing them would tell a caller which
    # emails are registered (same anti-enumeration reasoning as forgot-password).
    assert already_verified.json() == unknown.json()


# --- login / logout / me ---------------------------------------------------


def test_environment_defaults_to_development_with_a_lax_not_secure_cookie(monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    settings = Settings(_env_file=None)
    assert settings.environment == "development"
    assert settings.is_production is False
    assert settings.cookie_samesite == "lax"
    assert settings.cookie_secure is False


def test_environment_production_is_read_from_the_real_environment_variable(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    settings = Settings(_env_file=None)
    assert settings.is_production is True
    assert settings.cookie_samesite == "none"
    assert settings.cookie_secure is True


def test_login_sets_an_httponly_lax_cookie_in_development(client, engine):
    _register(client)
    client.post("/auth/verify-email", json={"token": read_verification_token(engine, "ann@example.com")})

    r = _login(client)
    assert r.status_code == 200
    assert r.json()["email"] == "ann@example.com"
    # Parsed straight from the raw Set-Cookie header - .cookies only exposes the
    # name/value, not the attributes this round's whole cookie/CORS design turns on.
    set_cookie = r.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    # development is ENVIRONMENT's default (and what _test_settings() leaves
    # unset) - not Secure, since there's nothing to protect on a laptop only
    # you can reach, and it matters below that this is the *absence* of the
    # attribute, not "secure=false" (Set-Cookie has no such value - the
    # attribute is a bare flag, included or not).
    assert "secure" not in set_cookie


def test_login_sets_a_secure_samesite_none_cookie_in_production(client, engine, production_settings):
    _register(client)
    client.post("/auth/verify-email", json={"token": read_verification_token(engine, "ann@example.com")})

    r = _login(client)
    assert r.status_code == 200
    set_cookie = r.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "secure" in set_cookie
    assert "samesite=none" in set_cookie


def test_login_rejects_wrong_password_and_unknown_email_identically(client, engine):
    _register(client)
    client.post("/auth/verify-email", json={"token": read_verification_token(engine, "ann@example.com")})

    wrong_password = _login(client, password="not the right one")
    unknown_email = _login(client, email="nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    # Same detail text too - see routers/auth.py's _INVALID_CREDENTIALS: telling
    # them apart would confirm which emails have accounts.
    assert wrong_password.json()["detail"] == unknown_email.json()["detail"]


def test_login_rejects_an_unverified_account_with_a_distinct_message(client):
    _register(client)  # never verified
    r = _login(client)
    assert r.status_code == 403
    assert "verify" in r.json()["detail"].lower()
    # This message is deliberately more specific than the generic invalid-
    # credentials one - see routers/auth.py's login docstring/comments for why
    # that's safe: it only shows once the password has already matched, which
    # is already proof of legitimate access to the account, not a guess.


def test_me_requires_a_valid_cookie(client, engine):
    _register(client)
    client.post("/auth/verify-email", json={"token": read_verification_token(engine, "ann@example.com")})
    login = _login(client)
    token = login.cookies.get(ACCESS_TOKEN_COOKIE)
    client.cookies.clear()

    ok = client.get("/auth/me", headers={"Cookie": f"{ACCESS_TOKEN_COOKIE}=" + token})
    assert ok.status_code == 200
    assert ok.json()["email"] == "ann@example.com"
    assert ok.json()["email_verified"] is True

    assert client.get("/auth/me").status_code == 401  # no cookie at all
    assert client.get("/auth/me", headers={"Cookie": f"{ACCESS_TOKEN_COOKIE}=garbage"}).status_code == 401


def test_logout_clears_the_cookie_and_ends_the_session(client, engine):
    _register(client)
    client.post("/auth/verify-email", json={"token": read_verification_token(engine, "ann@example.com")})
    _login(client)
    assert client.get("/auth/me").status_code == 200  # jar has the cookie from login above

    r = client.post("/auth/logout")
    assert r.status_code == 200
    assert client.get("/auth/me").status_code == 401


def test_a_downstream_route_also_honours_the_cookie_not_just_auth_me(client, engine):
    """Every other router (picks, progress, comments, ...) depends on the same
    CurrentUser as GET /auth/me - this checks that end to end through one
    representative route, rather than trusting that by inspection alone."""
    club = Club(client, engine)
    ann = club.join("Ann")
    ok = client.get(f"/groups/{club.group_id}/members", headers=club.h("Ann"))
    assert ok.status_code == 200

    # A structurally valid JWT for the same user, just signed with a different
    # secret than this server's - not a corrupted string, which PyJWT rejects on
    # malformed base64 alone (caught the first time this test was written: that
    # version still "passed" with signature verification itself mutated away
    # entirely, because the corrupted token never got that far). This is the
    # actual property worth proving: a token whose *signature* doesn't check out
    # is rejected, not just one that fails to parse at all.
    forged = pyjwt.encode({"sub": str(ann["user_id"]), "exp": 9999999999}, "a-completely-different-secret-32bytes+", algorithm="HS256")
    bad = client.get(f"/groups/{club.group_id}/members", headers={"Cookie": f"{ACCESS_TOKEN_COOKIE}={forged}"})
    assert bad.status_code == 401


# --- forgot-password / reset-password --------------------------------------


def test_forgot_password_gives_the_same_response_for_known_or_unknown_email(client, engine):
    _register(client)
    client.post("/auth/verify-email", json={"token": read_verification_token(engine, "ann@example.com")})

    known = client.post("/auth/forgot-password", json={"email": "ann@example.com"})
    unknown = client.post("/auth/forgot-password", json={"email": "nobody@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()

    # But only the real account actually got a usable token.
    assert read_password_reset_token(engine, "ann@example.com")


def test_reset_password_with_a_valid_token(client, engine):
    _register(client)
    client.post("/auth/verify-email", json={"token": read_verification_token(engine, "ann@example.com")})
    client.post("/auth/forgot-password", json={"email": "ann@example.com"})
    token = read_password_reset_token(engine, "ann@example.com")

    r = client.post("/auth/reset-password", json={"token": token, "new_password": "a brand new password"})
    assert r.status_code == 200

    assert _login(client, password=PASSWORD).status_code == 401  # old password: gone
    assert _login(client, password="a brand new password").status_code == 200  # new one works


def test_reset_password_rejects_an_unknown_or_expired_token(client, engine):
    _register(client)
    client.post("/auth/verify-email", json={"token": read_verification_token(engine, "ann@example.com")})

    unknown = client.post("/auth/reset-password", json={"token": "nope", "new_password": "a brand new password"})
    assert unknown.status_code == 400

    client.post("/auth/forgot-password", json={"email": "ann@example.com"})
    expired = read_password_reset_token(engine, "ann@example.com")
    _expire_token(engine, "password_reset_tokens", expired)
    r = client.post("/auth/reset-password", json={"token": expired, "new_password": "a brand new password"})
    assert r.status_code == 400
    assert _login(client, password=PASSWORD).status_code == 200  # old password still works


def test_reset_password_token_cannot_be_reused(client, engine):
    _register(client)
    client.post("/auth/verify-email", json={"token": read_verification_token(engine, "ann@example.com")})
    client.post("/auth/forgot-password", json={"email": "ann@example.com"})
    token = read_password_reset_token(engine, "ann@example.com")

    assert client.post("/auth/reset-password", json={"token": token, "new_password": "first new password"}).status_code == 200
    again = client.post("/auth/reset-password", json={"token": token, "new_password": "second new password"})
    assert again.status_code == 400


def test_reset_password_validation(client, engine):
    _register(client)
    client.post("/auth/verify-email", json={"token": read_verification_token(engine, "ann@example.com")})
    client.post("/auth/forgot-password", json={"email": "ann@example.com"})
    token = read_password_reset_token(engine, "ann@example.com")
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "short"}).status_code == 422


def _expire_token(engine, table: str, token: str) -> None:
    """Back-date a token's expires_at directly in the database - the only way to
    exercise "this link is too old now" without actually waiting out its real
    lifetime (24h for email verification, 1h for password reset)."""
    with engine.begin() as conn:
        conn.execute(
            text(f"UPDATE {table} SET expires_at = :expired WHERE token = :token"),
            {"expired": datetime.now(UTC) - timedelta(days=1), "token": token},
        )
