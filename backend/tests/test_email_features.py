"""EMAIL_FEATURES_ENABLED: what changes with it off (the default), what doesn't
with it on, email normalisation/validation, and scripts/reset_password.py - the
admin-side recovery path that replaces emailed reset links while the flag is off.

Every test here that needs a member registers by hand instead of via Club.join(),
because Club.join() runs register -> verify -> log in, and verify only exists with
the flag on (see the note in conftest.py's _test_settings).
"""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.models import EmailVerificationToken, PasswordResetToken, User
from app.routers import auth as auth_router
from app.security import ACCESS_TOKEN_COOKIE
from scripts import reset_password
from app.schemas.auth import SECURITY_QUESTIONS
from tests.conftest import TEST_DATABASE_URL, Club, read_password_reset_token

PASSWORD = "correct horse battery staple"
BACKEND_DIR = Path(__file__).resolve().parent.parent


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


def _db(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)()


# --- the flag itself ----------------------------------------------------------


def test_the_flag_defaults_to_off_and_nothing_email_related_is_required(monkeypatch):
    for var in ("EMAIL_FEATURES_ENABLED", "RESEND_API_KEY", "FROM_EMAIL", "FRONTEND_URL"):
        monkeypatch.delenv(var, raising=False)
    settings = Settings(_env_file=None)  # ignore backend/.env - it may set any of these
    assert settings.email_features_enabled is False
    assert (settings.resend_api_key, settings.from_email) == ("", "")
    assert settings.frontend_url  # has a usable default; not required to be set


def test_the_flag_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("EMAIL_FEATURES_ENABLED", "true")
    assert Settings(_env_file=None).email_features_enabled is True
    monkeypatch.setenv("EMAIL_FEATURES_ENABLED", "false")
    assert Settings(_env_file=None).email_features_enabled is False


def test_auth_config_reports_the_flag_publicly(client, set_email_features):
    set_email_features(False)
    r = client.get("/auth/config")  # no session needed
    assert r.status_code == 200
    assert r.json()["email_features_enabled"] is False
    set_email_features(True)
    assert client.get("/auth/config").json()["email_features_enabled"] is True


# --- OFF ------------------------------------------------------------------------


def test_off_register_creates_a_verified_account_and_sends_nothing(client, engine, set_email_features):
    set_email_features(False)
    with patch.object(auth_router.email_service, "send_verification_email") as send:
        r = _register(client)
    assert r.status_code == 201
    assert r.json()["verification_required"] is False
    send.assert_not_called()

    with _db(engine) as db:
        user = db.scalar(select(User).where(User.email == "ann@example.com"))
        assert user.email_verified is True
        assert db.scalar(select(EmailVerificationToken)) is None  # no token minted either


def test_off_a_new_account_can_log_in_immediately(client, set_email_features):
    set_email_features(False)
    _register(client)
    r = _login(client)
    assert r.status_code == 200
    assert r.json()["email_verified"] is True
    assert ACCESS_TOKEN_COOKIE in r.cookies
    assert client.get("/auth/me").status_code == 200  # jar has the cookie from that login


def test_off_login_does_not_block_an_account_still_marked_unverified(client, engine, set_email_features):
    # Registered while the flag was on (so genuinely unverified), then it was turned
    # off: that account must not be locked out by a check nothing can satisfy anymore.
    set_email_features(True)
    _register(client)
    assert _login(client).status_code == 403

    set_email_features(False)
    assert _login(client).status_code == 200


def test_off_wrong_password_is_still_rejected(client, set_email_features):
    set_email_features(False)
    _register(client)
    assert _login(client, password="not the right one").status_code == 401


@pytest.mark.parametrize(
    "path, body",
    [
        ("/auth/verify-email", {"token": "x"}),
        ("/auth/resend-verification", {"email": "ann@example.com"}),
        ("/auth/forgot-password", {"email": "ann@example.com"}),
        ("/auth/reset-password", {"token": "x", "new_password": "a brand new password"}),
    ],
)
def test_off_the_email_routes_answer_a_clear_404(client, set_email_features, path, body):
    set_email_features(False)
    r = client.post(path, json=body)
    assert r.status_code == 404
    assert "turned off" in r.json()["detail"].lower()
    # Same answer for a body that would otherwise be a 422 - the guard runs first,
    # so a disabled route never leaks its own validation rules.
    assert client.post(path, json={"nonsense": True}).status_code == 404


def test_off_forgot_password_does_not_mint_a_reset_token(client, engine, set_email_features):
    set_email_features(False)
    _register(client)
    with patch.object(auth_router.email_service, "send_password_reset_email") as send:
        client.post("/auth/forgot-password", json={"email": "ann@example.com"})
    send.assert_not_called()
    with _db(engine) as db:
        assert db.scalar(select(PasswordResetToken)) is None


def test_off_an_old_reset_link_from_before_the_switch_stops_working(client, engine, set_email_features):
    set_email_features(True)
    _register(client)
    client.post("/auth/forgot-password", json={"email": "ann@example.com"})
    token = read_password_reset_token(engine, "ann@example.com")

    set_email_features(False)
    r = client.post("/auth/reset-password", json={"token": token, "new_password": "a brand new password"})
    assert r.status_code == 404
    # Back on: the account registered while it was on, so it's unverified. A 403
    # (not 401) only ever appears once the password has matched - so this proves the
    # rejected reset really left the original password in place.
    set_email_features(True)
    assert _login(client, password=PASSWORD).status_code == 403
    assert _login(client, password="a brand new password").status_code == 401


def test_off_the_rest_of_the_app_works_for_an_account_that_never_verified(client, engine, set_email_features):
    """End to end: register with the flag off, sign in, found a club, and use it -
    nothing anywhere else in the app depends on email having been verified."""
    set_email_features(False)
    assert _register(client).status_code == 201
    login = _login(client)
    headers = {"Cookie": f"{ACCESS_TOKEN_COOKIE}={login.cookies.get(ACCESS_TOKEN_COOKIE)}"}
    client.cookies.clear()

    group = client.post("/groups", json={"name": "No Email Club"}, headers=headers)
    assert group.status_code == 201
    assert client.get("/groups/mine", headers=headers).json()[0]["name"] == "No Email Club"
    book = client.post("/books", json={"title": "Dune", "author": "Frank Herbert", "total_pages": 400}, headers=headers).json()
    pick = client.post(f"/groups/{group.json()['id']}/picks", json={"book_id": book["id"]}, headers=headers)
    assert pick.status_code == 201


# --- ON: unchanged --------------------------------------------------------------


def test_on_register_still_requires_verification(client, engine, set_email_features):
    set_email_features(True)
    with patch.object(auth_router.email_service, "send_verification_email") as send:
        r = _register(client)
    assert r.json()["verification_required"] is True
    send.assert_called_once()
    with _db(engine) as db:
        assert db.scalar(select(User).where(User.email == "ann@example.com")).email_verified is False
    assert _login(client).status_code == 403


def test_on_the_email_routes_are_reachable(client, set_email_features):
    set_email_features(True)
    assert client.post("/auth/forgot-password", json={"email": "nobody@example.com"}).status_code == 200
    assert client.post("/auth/resend-verification", json={"email": "nobody@example.com"}).status_code == 200
    assert client.post("/auth/verify-email", json={"token": "nope"}).status_code == 400
    assert client.post("/auth/reset-password", json={"token": "nope", "new_password": "a brand new password"}).status_code == 400


# --- email normalisation and validation ---------------------------------------


def test_emails_that_differ_only_by_case_are_the_same_account(client, engine, set_email_features):
    set_email_features(False)
    assert _register(client, email="Me@X.com").status_code == 201
    assert _register(client, email="me@x.com").status_code == 409
    assert _register(client, email="ME@x.COM").status_code == 409

    with _db(engine) as db:
        assert [u.email for u in db.scalars(select(User))] == ["me@x.com"]  # stored lowercase

    for spelling in ("me@x.com", "Me@X.com", "ME@X.COM", "  me@x.com  "):
        assert _login(client, email=spelling).status_code == 200, spelling


def test_normalisation_also_applies_to_the_email_routes(client, engine, set_email_features):
    set_email_features(True)
    _register(client, email="Me@X.com")
    r = client.post("/auth/forgot-password", json={"email": "ME@x.com"})
    assert r.status_code == 200
    assert read_password_reset_token(engine, "me@x.com")  # found the same account despite the case
    client.post("/auth/resend-verification", json={"email": " Me@X.COM "})  # no error


@pytest.mark.parametrize(
    "bad",
    ["", "plainaddress", "me@x", "me@x.c", "@x.com", "me@", "me@@x.com", "a b@x.com", "me@localhost", ".me@x.com", "me..dot@x.com"],
)
def test_malformed_emails_are_rejected(client, set_email_features, bad):
    set_email_features(False)
    assert _register(client, email=bad).status_code == 422, bad
    assert _login(client, email=bad).status_code == 422, bad


def test_plus_addressing_and_unicode_local_parts_are_accepted(client, set_email_features):
    set_email_features(False)
    assert _register(client, email="me+books@x.com").status_code == 201
    assert _register(client, email="ünï@x.com", name="U").status_code == 201


# --- scripts/reset_password.py -------------------------------------------------


@pytest.fixture
def ann(club, engine):
    """(Session factory bound to the test DB, the club, Ann's email)."""
    return sessionmaker(bind=engine, expire_on_commit=False), club, "ann@example.com"


def test_script_sets_a_password_the_app_then_accepts(ann):
    Session, club, email = ann
    assert reset_password.main([email, "a brand new password"], session_factory=Session) == 0
    assert _login(club.client, email=email, password="a brand new password").status_code == 200
    assert _login(club.client, email=email, password=PASSWORD).status_code == 401  # the old one is gone


def test_script_matches_the_email_however_it_is_cased(ann):
    Session, club, _ = ann
    assert reset_password.main(["  ANN@Example.COM ", "a brand new password"], session_factory=Session) == 0
    assert _login(club.client, password="a brand new password").status_code == 200


def test_script_stores_a_real_bcrypt_hash_not_the_plaintext(ann):
    Session, _, email = ann
    reset_password.main([email, "a brand new password"], session_factory=Session)
    with Session() as db:
        stored = db.scalar(select(User.hashed_password).where(User.email == email))
    assert stored.startswith("$2") and "a brand new password" not in stored


def test_script_reports_an_unknown_account_and_changes_nothing(ann, capsys):
    Session, club, email = ann
    assert reset_password.main(["nobody@example.com", "a brand new password"], session_factory=Session) == 1
    assert "no account" in capsys.readouterr().err.lower()
    assert _login(club.client, email=email).status_code == 200  # everyone else untouched


@pytest.mark.parametrize("password", ["short", "x" * 73])
def test_script_enforces_the_same_password_rules_as_the_app(ann, capsys, password):
    Session, club, email = ann
    assert reset_password.main([email, password], session_factory=Session) == 2
    assert password not in capsys.readouterr().err  # never echoes a password back
    assert _login(club.client, email=email).status_code == 200  # unchanged


def test_script_rejects_a_malformed_email(ann):
    Session, _, _ = ann
    assert reset_password.main(["not-an-email", "a brand new password"], session_factory=Session) == 2


def test_script_prompts_when_no_password_is_given(ann):
    Session, club, email = ann
    with patch("getpass.getpass", side_effect=["a brand new password", "a brand new password"]):
        assert reset_password.main([email], session_factory=Session) == 0
    assert _login(club.client, email=email, password="a brand new password").status_code == 200


def test_script_prompt_mismatch_changes_nothing(ann):
    Session, club, email = ann
    with patch("getpass.getpass", side_effect=["a brand new password", "something else entirely"]):
        with pytest.raises(SystemExit):
            reset_password.main([email], session_factory=Session)
    assert _login(club.client, email=email).status_code == 200


def test_script_also_drops_an_outstanding_reset_link(ann, engine, set_email_features):
    Session, club, email = ann
    club.client.post("/auth/forgot-password", json={"email": email})
    assert read_password_reset_token(engine, email)

    reset_password.main([email, "a brand new password"], session_factory=Session)
    with Session() as db:
        assert db.scalar(select(PasswordResetToken)) is None


@pytest.mark.parametrize("how", [["-m", "scripts.reset_password"], ["scripts/reset_password.py"]])
def test_script_runs_as_a_real_command_against_the_database(ann, how):
    """Both documented ways of running it, as an actual subprocess (own interpreter,
    own database connection, exit status), not just calling main() in-process."""
    _, club, email = ann
    env = {**os.environ, "DATABASE_URL": TEST_DATABASE_URL}
    r = subprocess.run(
        [sys.executable, *how, email.upper(), "a brand new password"],
        cwd=BACKEND_DIR, env=env, capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stderr
    assert "Password updated" in r.stdout
    assert _login(club.client, email=email, password="a brand new password").status_code == 200
