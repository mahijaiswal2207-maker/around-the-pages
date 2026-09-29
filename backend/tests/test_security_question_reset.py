"""Security-question password recovery: independent of EMAIL_FEATURES_ENABLED
(routers/auth.py's /auth/forgot-password/lookup and /reset), and of what happens
to an account that predates this feature (models.py's User.security_question is
nullable precisely for that - see migration 0006).
"""

from unittest.mock import patch

from sqlalchemy import select, update
from sqlalchemy.orm import sessionmaker

from app.models import User
from app.routers import auth as auth_router
from app.schemas.auth import SECURITY_QUESTIONS
from app.security import ACCESS_TOKEN_COOKIE
from tests.conftest import read_password_reset_token, read_verification_token

PASSWORD = "correct horse battery staple"
ANSWER = "Fluffy"
QUESTION = SECURITY_QUESTIONS[0]


def _register(client, email="ann@example.com", password=PASSWORD, question=QUESTION, answer=ANSWER, name="Ann"):
    return client.post(
        "/auth/register",
        json={"email": email, "password": password, "name": name, "security_question": question, "security_answer": answer},
    )


def _login(client, email="ann@example.com", password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def _lookup(client, email="ann@example.com"):
    return client.post("/auth/forgot-password/lookup", json={"email": email})


def _reset(client, email="ann@example.com", answer=ANSWER, new_password="a brand new password"):
    return client.post(
        "/auth/forgot-password/reset", json={"email": email, "security_answer": answer, "new_password": new_password}
    )


def _clear_security_question(engine, email: str) -> None:
    """Simulate an account that predates this feature: nulled question/answer,
    exactly what migration 0006 leaves an existing row as (nothing to backfill
    from)."""
    with sessionmaker(bind=engine, expire_on_commit=False)() as db:
        db.execute(update(User).where(User.email == email).values(security_question=None, security_answer_hash=None))
        db.commit()


# --- registration ---------------------------------------------------------------


def test_register_requires_a_security_question_and_answer(client, set_email_features):
    set_email_features(False)
    assert client.post(
        "/auth/register", json={"email": "a@example.com", "password": PASSWORD, "name": "A", "security_answer": ANSWER}
    ).status_code == 422
    assert client.post(
        "/auth/register", json={"email": "a@example.com", "password": PASSWORD, "name": "A", "security_question": QUESTION}
    ).status_code == 422


def test_register_rejects_a_question_outside_the_fixed_list(client, set_email_features):
    set_email_features(False)
    r = _register(client, question="What is your favorite color?")  # not one of SECURITY_QUESTIONS
    assert r.status_code == 422


def test_register_rejects_a_blank_answer(client, set_email_features):
    set_email_features(False)
    assert _register(client, answer="   ").status_code == 422


def test_auth_config_lists_the_exact_fixed_questions(client):
    r = client.get("/auth/config")
    assert r.json()["security_questions"] == list(SECURITY_QUESTIONS)


def test_the_stored_answer_is_hashed_not_plaintext(client, engine, set_email_features):
    set_email_features(False)
    _register(client)
    with sessionmaker(bind=engine, expire_on_commit=False)() as db:
        user = db.scalar(select(User).where(User.email == "ann@example.com"))
    assert user.security_question == QUESTION
    assert user.security_answer_hash.startswith("$2")  # a real bcrypt hash
    assert ANSWER not in user.security_answer_hash
    assert ANSWER.lower() not in user.security_answer_hash


# --- lookup (step 1) --------------------------------------------------------------


def test_lookup_returns_the_question_for_an_account_that_has_one(client, set_email_features):
    set_email_features(False)
    _register(client)
    r = _lookup(client)
    assert r.status_code == 200
    assert r.json() == {"security_question": QUESTION}


def test_lookup_rejects_an_unknown_email(client, set_email_features):
    set_email_features(False)
    r = _lookup(client, email="nobody@example.com")
    assert r.status_code == 404
    assert "no account" in r.json()["detail"].lower()


def test_lookup_on_a_pre_migration_account_points_at_the_admin_script(client, engine, set_email_features):
    set_email_features(False)
    _register(client)
    _clear_security_question(engine, "ann@example.com")

    r = _lookup(client)
    assert r.status_code == 409
    detail = r.json()["detail"].lower()
    assert "security question" in detail
    assert "admin" in detail or "reset it for you" in detail
    # A genuinely different message from "no such account" - not just a different
    # status code - so the frontend can show the right one of two, not just "an error".
    assert detail != _lookup(client, email="nobody@example.com").json()["detail"].lower()


def test_lookup_email_is_case_insensitive(client, set_email_features):
    set_email_features(False)
    _register(client, email="Ann@Example.com")
    assert _lookup(client, email="ANN@EXAMPLE.COM").status_code == 200


def test_lookup_works_with_email_features_on_or_off(client, set_email_features):
    for enabled in (False, True):
        set_email_features(enabled)
        _register(client, email=f"ann-{enabled}@example.com")
        assert _lookup(client, email=f"ann-{enabled}@example.com").status_code == 200


# --- reset (step 2) ----------------------------------------------------------------


def test_reset_with_the_right_answer_changes_the_password(client, set_email_features):
    set_email_features(False)
    _register(client)
    r = _reset(client)
    assert r.status_code == 200

    assert _login(client, password=PASSWORD).status_code == 401  # old password: gone
    assert _login(client, password="a brand new password").status_code == 200  # new one works


def test_reset_normalizes_the_answer_like_registration_did(client, set_email_features):
    set_email_features(False)
    _register(client, answer="  Fluffy  ")  # extra whitespace, mixed case
    for spelling in ("fluffy", "FLUFFY", "  fLuFfY  "):
        r = client.post(
            "/auth/forgot-password/reset",
            json={"email": "ann@example.com", "security_answer": spelling, "new_password": f"new password for {spelling}"},
        )
        assert r.status_code == 200, spelling
        assert _login(client, password=f"new password for {spelling}").status_code == 200


def test_reset_rejects_the_wrong_answer_and_changes_nothing(client, set_email_features):
    set_email_features(False)
    _register(client)
    r = _reset(client, answer="not the answer")
    assert r.status_code == 400
    assert "didn't match" in r.json()["detail"].lower()
    assert _login(client, password=PASSWORD).status_code == 200  # unchanged


def test_reset_rejects_an_unknown_email_with_the_same_generic_message(client, set_email_features):
    set_email_features(False)
    _register(client)
    unknown = _reset(client, email="nobody@example.com")
    wrong = _reset(client, answer="not the answer")
    assert unknown.status_code == wrong.status_code == 400
    # Unlike lookup, reset never distinguishes *why* it failed - see the module
    # docstring on forgot_password_reset_by_security_answer for why that line is
    # drawn differently at this step.
    assert unknown.json()["detail"] == wrong.json()["detail"]


def test_reset_on_a_pre_migration_account_gets_the_same_generic_message_not_409(client, engine, set_email_features):
    set_email_features(False)
    _register(client)
    _clear_security_question(engine, "ann@example.com")

    r = _reset(client)
    assert r.status_code == 400  # not 409 - reset never reveals *why* it failed
    assert "didn't match" in r.json()["detail"].lower()
    assert _login(client, password=PASSWORD).status_code == 200  # unchanged


def test_reset_on_a_pre_migration_account_never_calls_verify_password_at_all(client, engine, set_email_features):
    """A None security_answer_hash is rejected by its own explicit check
    (`not user.security_answer_hash`), not by happening to fall through to
    verify_password and relying on however passlib handles a None hash -
    verified directly (see app/security.py: it currently returns False, not an
    exception, for a None hash) rather than just assumed. This test pins the
    *short-circuit itself*, which a "does the request still fail?" test alone
    can't tell apart from that passlib behavior - confirmed by mutation testing:
    deleting the explicit check left every other test in this file passing."""
    set_email_features(False)
    _register(client)
    _clear_security_question(engine, "ann@example.com")

    with patch.object(auth_router, "verify_password") as verify:
        r = _reset(client)
    assert r.status_code == 400
    verify.assert_not_called()


def test_reset_email_is_case_insensitive(client, set_email_features):
    set_email_features(False)
    _register(client, email="Ann@Example.com")
    r = client.post(
        "/auth/forgot-password/reset",
        json={"email": "ANN@example.COM", "security_answer": ANSWER, "new_password": "a brand new password"},
    )
    assert r.status_code == 200
    assert _login(client, email="ann@example.com", password="a brand new password").status_code == 200


def test_reset_works_with_email_features_on_or_off(client, engine, set_email_features):
    for enabled in (False, True):
        set_email_features(enabled)
        # Lowercase by construction, not str(enabled) ("True"/"False") - the
        # backend normalizes and stores emails lowercase (NormalizedEmail), so a
        # test that looks one up directly by a not-yet-normalized local variable
        # (as this one does, via read_verification_token) has to match that itself.
        email = f"ann-{'on' if enabled else 'off'}@example.com"
        _register(client, email=email)
        r = _reset(client, email=email, new_password=f"new password for {enabled}")
        assert r.status_code == 200
        # The security-answer reset only ever proves the answer and sets a new
        # password - it's deliberately orthogonal to email verification, not a
        # backdoor around it, so a still-unverified account (features on) has to
        # verify separately before the new password actually signs it in.
        if enabled:
            client.post("/auth/verify-email", json={"token": read_verification_token(engine, email)})
        assert _login(client, email=email, password=f"new password for {enabled}").status_code == 200


def test_the_security_question_survives_a_reset_and_can_be_used_again(client, set_email_features):
    """Unlike a one-time emailed link, the question/answer aren't consumed - the
    same pair works for a second reset later."""
    set_email_features(False)
    _register(client)
    _reset(client, new_password="first new password")
    assert _lookup(client).status_code == 200

    r = _reset(client, new_password="second new password")
    assert r.status_code == 200
    assert _login(client, password="second new password").status_code == 200


def test_a_successful_security_answer_reset_invalidates_an_outstanding_emailed_reset_link(client, engine, set_email_features):
    set_email_features(True)  # email features must be on to mint an emailed link at all
    _register(client)
    client.post("/auth/verify-email", json={"token": read_verification_token(engine, "ann@example.com")})
    client.post("/auth/forgot-password", json={"email": "ann@example.com"})
    emailed_token = read_password_reset_token(engine, "ann@example.com")

    assert _reset(client, new_password="a brand new password").status_code == 200

    r = client.post("/auth/reset-password", json={"token": emailed_token, "new_password": "yet another password"})
    assert r.status_code == 400  # the emailed link no longer works
    assert _login(client, password="a brand new password").status_code == 200  # the security-answer reset stands


def test_reset_validates_the_new_password_the_same_way_registration_does(client, set_email_features):
    set_email_features(False)
    _register(client)
    r = _reset(client, new_password="short")
    assert r.status_code == 422
    assert _login(client, password=PASSWORD).status_code == 200  # unchanged


# --- end to end through the real cookie/session, not just status codes -----------


def test_after_reset_the_new_password_signs_in_for_real(client, set_email_features):
    set_email_features(False)
    _register(client)
    _reset(client, new_password="a brand new password")

    login = _login(client, password="a brand new password")
    assert login.status_code == 200
    assert ACCESS_TOKEN_COOKIE in login.cookies
    assert client.get("/auth/me").json()["email"] == "ann@example.com"
