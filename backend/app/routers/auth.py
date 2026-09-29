"""Registration, email verification, login/logout, and password reset.

Two modes, chosen by the EMAIL_FEATURES_ENABLED setting (default OFF - see
app/config.py), so the app works with no email service or domain at all:

  OFF  register creates an already-verified account and sends nothing; login
       doesn't look at email_verified; the verify / resend-verification /
       forgot-password / reset-password routes answer 404 "turned off" (see
       require_email_features). Recovering a forgotten password is a security-
       question self-serve reset (below), or, for an account with no question
       set, an admin job: backend/scripts/reset_password.py.
  ON   everything below behaves as it always did: unverified accounts can't log
       in, and verification / reset links are emailed (or logged, if Resend
       isn't configured).

None of the email code was removed to get here - the token tables,
services/email.py and every route are still there, just unreachable while off.

Separately from either mode: /auth/forgot-password/lookup and /reset-password
below are a *second*, independent way to recover a forgotten password - a
security question set at registration, checked with no email involved at all.
They work the same whether EMAIL_FEATURES_ENABLED is on or off (no
require_email_features dependency on either), and are the only self-service
option while it's off. An account created before this feature existed has no
question set and can't use them - see the lookup route.

See app/deps.py's module docstring for how the JWT cookie this router issues
gets read back on every other request, and app/security.py for the hashing/JWT/
token-generation primitives this router is built on.
"""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.config import Settings, get_settings
from app.deps import DB, CurrentUser
from app.models import EmailVerificationToken, PasswordResetToken, User
from app.schemas.auth import (
    SECURITY_QUESTIONS,
    AuthConfigOut,
    ForgotPasswordIn,
    ForgotPasswordLookupIn,
    LoginIn,
    MeOut,
    MessageOut,
    RegisterIn,
    RegisterOut,
    ResendVerificationIn,
    ResetBySecurityAnswerIn,
    ResetPasswordIn,
    SecurityQuestionOut,
    VerifyEmailIn,
)
from app.security import ACCESS_TOKEN_COOKIE, create_access_token, generate_token, hash_password, verify_password
from app.services import email as email_service

router = APIRouter(prefix="/auth", tags=["auth"])

_EMAIL_VERIFICATION_LIFETIME = timedelta(hours=24)
_PASSWORD_RESET_LIFETIME = timedelta(hours=1)

_INVALID_CREDENTIALS = "Incorrect email or password"
# Same wording used for "no such account" and "wrong password", deliberately -
# distinguishing them would tell a guesser which emails are registered.
_GENERIC_SENT_MESSAGE = MessageOut(
    message="If an account exists for that email, we've sent instructions to it."
)

_NO_ACCOUNT = "No account found with that email address."
# Deliberately more specific than a generic "not found" - see the module-level
# note on the two lookup/reset routes, and the privacy trade-off called out there
# and in README.md: this already confirms the email is (or isn't) registered, one
# step earlier than the reset itself does, in exchange for self-service recovery
# with no email involved. Telling "no account" apart from "account exists but
# can't self-serve" is a refinement of that same already-accepted trade-off, not
# a new one - both already say whether the email is registered.
_NO_SECURITY_QUESTION = (
    "This account doesn't have a security question set up (it was created before this feature "
    "existed) and can't reset its password this way. Ask whoever runs this club's server to reset "
    "it for you."
)
_ANSWER_MISMATCH = "That answer didn't match. Nothing was changed."


_EMAIL_DISABLED = "Email features are turned off on this server."


def require_email_features(settings: Settings = Depends(get_settings)) -> None:
    """Guard for every route that only means anything with an email service behind
    it. A dependency, not a check inside each route, so it can't be forgotten on one
    - and it runs before request-body validation, so a disabled route answers
    the same 404 whatever was posted to it (verified, not assumed).

    404 rather than 501: as far as this server is configured, that feature doesn't
    exist - and the message says so plainly instead of leaving a caller guessing
    whether they mistyped a URL.
    """
    if not settings.email_features_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _EMAIL_DISABLED)


_email_only = [Depends(require_email_features)]


@router.get("/config", response_model=AuthConfigOut)
def auth_config(settings: Settings = Depends(get_settings)) -> AuthConfigOut:
    """How this server is set up, for the frontend to read instead of hardcoding -
    which sign-up flow to run, whether to show "Forgot password?". Public, and
    nothing secret: the same fact is visible to anyone from what /auth/register
    and /auth/forgot-password do."""
    return AuthConfigOut(
        email_features_enabled=settings.email_features_enabled,
        security_questions=list(SECURITY_QUESTIONS),
    )


def _set_auth_cookie(response: Response, user_id: int, settings: Settings) -> None:
    response.set_cookie(
        ACCESS_TOKEN_COOKIE,
        create_access_token(user_id, settings),
        max_age=settings.jwt_expiry_days * 24 * 60 * 60,
        httponly=True,
        # Secure requires HTTPS - except browsers special-case http://localhost as
        # a "potentially trustworthy" origin for exactly this purpose, which is why
        # this can stay unconditionally True instead of only in production (and
        # was checked directly: a Secure cookie set over http://localhost during
        # this round's manual verification really was sent back on the next request).
        secure=True,
        samesite=settings.cookie_samesite,
        path="/",
    )


def _issue_verification_token(db: DB, user: User, settings: Settings) -> None:
    """Mint a fresh EmailVerificationToken and (try to) email it. Deletes any
    tokens the account already had first - registering twice in a row, or hitting
    "resend", should leave exactly one valid link outstanding, not several, only
    the newest of which the account holder actually got."""
    db.execute(delete(EmailVerificationToken).where(EmailVerificationToken.user_id == user.id))
    token = generate_token()
    db.add(
        EmailVerificationToken(
            user_id=user.id, token=token, expires_at=datetime.now(UTC) + _EMAIL_VERIFICATION_LIFETIME
        )
    )
    db.commit()
    email_service.send_verification_email(
        to=user.email,
        name=user.name,
        verify_url=f"{settings.frontend_url}/verify-email?token={token}",
        settings=settings,
    )


@router.post("/register", response_model=RegisterOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: DB, settings: Settings = Depends(get_settings)) -> RegisterOut:
    """Create an account. Never logs the caller in itself (see RegisterOut).

    Email features ON: the account starts unverified and a verification link is
    emailed. OFF: it is created already verified and no email is attempted, so the
    person can sign in immediately.

    body.email is already trimmed and lowercased (schemas/auth.py's
    NormalizedEmail), so "Me@x.com" and "me@x.com" collide on the unique index.
    """
    user = User(
        email=body.email,
        hashed_password=hash_password(body.password),
        name=body.name,
        email_verified=not settings.email_features_enabled,
        security_question=body.security_question,
        # Same hash_password bcrypt call a password gets (see models.py's User
        # docstring) - body.security_answer already arrived normalized (schemas/
        # auth.py's SecurityAnswer), so this is exactly what gets checked against
        # at reset time, no re-normalizing needed on either end.
        security_answer_hash=hash_password(body.security_answer),
    )
    db.add(user)
    try:
        db.flush()  # surfaces the unique-email violation before we mint a token for it
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with that email already exists") from exc

    if not settings.email_features_enabled:
        db.commit()
        return RegisterOut(
            email=user.email, message="Account created. You can sign in now.", verification_required=False
        )

    _issue_verification_token(db, user, settings)
    return RegisterOut(
        email=user.email,
        message="Check your email to verify your account before signing in.",
        verification_required=True,
    )


@router.post("/verify-email", response_model=MessageOut, dependencies=_email_only)
def verify_email(body: VerifyEmailIn, db: DB) -> MessageOut:
    row = db.scalar(select(EmailVerificationToken).where(EmailVerificationToken.token == body.token))
    if row is None or row.expires_at < datetime.now(UTC):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "That verification link is invalid or has expired")

    user = db.get(User, row.user_id)
    user.email_verified = True
    # All of this account's outstanding tokens, not just the one used - a second
    # unconsumed link (from an earlier "resend", say) shouldn't stay live once
    # the account is already verified.
    db.execute(delete(EmailVerificationToken).where(EmailVerificationToken.user_id == user.id))
    db.commit()
    return MessageOut(message="Your email is verified - you can sign in now.")


@router.post("/resend-verification", response_model=MessageOut, dependencies=_email_only)
def resend_verification(body: ResendVerificationIn, db: DB, settings: Settings = Depends(get_settings)) -> MessageOut:
    """Same anti-enumeration shape as /auth/forgot-password below: whether or not
    this email belongs to an account (verified, unverified, or nonexistent), the
    response is identical, and only an unverified account actually gets an email.
    """
    user = db.scalar(select(User).where(User.email == body.email))
    if user is not None and not user.email_verified:
        _issue_verification_token(db, user, settings)
    return _GENERIC_SENT_MESSAGE


@router.post("/login", response_model=MeOut)
def login(body: LoginIn, response: Response, db: DB, settings: Settings = Depends(get_settings)) -> User:
    user = db.scalar(select(User).where(User.email == body.email))
    # Checking the password even when no user was found (against a fixed dummy
    # hash) would keep the response time similar whether or not the email exists -
    # skipped here as more rigor than a private book club's login needs, but
    # worth naming as the standard mitigation for a timing side-channel here.
    if user is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, _INVALID_CREDENTIALS)
    # Checked *after* the password matches: this message confirms the account
    # exists, which a wrong-password attempt on a stranger's email must not do.
    # Only enforced with email features ON: with them off there is no way to
    # verify, so an account that's still marked unverified (registered while they
    # were on, then the flag turned off) must not be locked out by it.
    if settings.email_features_enabled and not user.email_verified:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Please verify your email before signing in - check your inbox, or use "
            "\"resend verification email\" if the link expired.",
        )
    _set_auth_cookie(response, user.id, settings)
    return user


@router.post("/logout", response_model=MessageOut)
def logout(response: Response) -> MessageOut:
    response.delete_cookie(ACCESS_TOKEN_COOKIE, path="/")
    return MessageOut(message="Signed out.")


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser) -> User:
    return user


@router.post("/forgot-password", response_model=MessageOut, dependencies=_email_only)
def forgot_password(body: ForgotPasswordIn, db: DB, settings: Settings = Depends(get_settings)) -> MessageOut:
    user = db.scalar(select(User).where(User.email == body.email))
    if user is not None:
        # One live reset link at a time, same reasoning as verification tokens.
        db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
        token = generate_token()
        db.add(
            PasswordResetToken(
                user_id=user.id, token=token, expires_at=datetime.now(UTC) + _PASSWORD_RESET_LIFETIME
            )
        )
        db.commit()
        email_service.send_password_reset_email(
            to=user.email,
            name=user.name,
            reset_url=f"{settings.frontend_url}/reset-password?token={token}",
            settings=settings,
        )
    # Identical response whether or not `user` was found - see _GENERIC_SENT_MESSAGE.
    return _GENERIC_SENT_MESSAGE


@router.post("/reset-password", response_model=MessageOut, dependencies=_email_only)
def reset_password(body: ResetPasswordIn, db: DB) -> MessageOut:
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token == body.token))
    if row is None or row.expires_at < datetime.now(UTC):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "That reset link is invalid or has expired")

    user = db.get(User, row.user_id)
    user.hashed_password = hash_password(body.new_password)
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    db.commit()
    # Note (also called out in README/BUILD_NOTES): existing JWTs issued before
    # this reset stay valid until they expire on their own. JWTs are stateless by
    # design here - nothing server-side tracks which ones have been issued - so
    # there's nothing to revoke. A short jwt_expiry_days and re-authenticating for
    # anything more sensitive than this app ever does is the mitigation; a real
    # token-revocation list would be the fix if that stops being good enough.
    return MessageOut(message="Your password has been reset. You can sign in with it now.")


# ---------------------------------------------------------------------------
# Security-question recovery: independent of EMAIL_FEATURES_ENABLED (no
# require_email_features dependency on either route below) - see this module's
# docstring. Two steps, not one, unlike the emailed reset above: there's no link
# to click that already proves the request is legitimate, so step 1 has to hand
# back *something* (the question) before step 2 can be attempted at all.
# ---------------------------------------------------------------------------


@router.post("/forgot-password/lookup", response_model=SecurityQuestionOut)
def forgot_password_lookup(body: ForgotPasswordLookupIn, db: DB) -> SecurityQuestionOut:
    """Step 1: given an email, return that account's security question.

    Two distinct failures, not one generic "can't help you" - see _NO_ACCOUNT and
    _NO_SECURITY_QUESTION above for why that's an acceptable refinement of the
    privacy trade-off this endpoint already makes, not a new one: unlike login's
    single generic 401 (where "wrong password" and "unknown email" really must
    stay indistinguishable), this route's entire job is "tell the caller something
    about this email" - it has no secret to protect the way a password does.
    """
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NO_ACCOUNT)
    if not user.security_question:
        raise HTTPException(status.HTTP_409_CONFLICT, _NO_SECURITY_QUESTION)
    return SecurityQuestionOut(security_question=user.security_question)


@router.post("/forgot-password/reset", response_model=MessageOut)
def forgot_password_reset_by_security_answer(body: ResetBySecurityAnswerIn, db: DB) -> MessageOut:
    """Step 2: the answer, checked against the hash from registration, sets a new
    password. Every way this can fail - unknown email, no question set, wrong
    answer - gets the same generic message and status: by this point the caller is
    trying to *prove* they own the account, not just asking about it, so (unlike
    lookup above) nothing here should say more than "that didn't work" - the same
    shape login's generic 401 already uses for "wrong password" vs "unknown email".
    """
    user = db.scalar(select(User).where(User.email == body.email))
    if (
        user is None
        or not user.security_answer_hash
        or not verify_password(body.security_answer, user.security_answer_hash)
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, _ANSWER_MISMATCH)

    user.hashed_password = hash_password(body.new_password)
    # Whichever recovery path succeeds first invalidates the other's in-flight
    # attempt - same reasoning as the emailed reset deleting its own token below:
    # an old, unrelated emailed link shouldn't still work after this.
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    db.commit()
    # Same JWT-revocation note as reset_password above: existing sessions aren't
    # invalidated by this, there's nothing server-side tracking them to revoke.
    return MessageOut(message="Your password has been reset. You can sign in with it now.")
