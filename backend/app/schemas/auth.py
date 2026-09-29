from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_validator

from app.schemas.common import ORMModel, _clean_name


def normalize_email(value: str) -> str:
    """The one canonical form of an email address in this app: lowercased, so
    "Me@X.com" and "me@x.com" are the same account.

    EmailStr (which this runs after) already rejects malformed addresses and strips
    surrounding whitespace - checked directly - but it only lowercases the
    *domain*: the local part keeps whatever case it was typed in, so on its own it
    would let "Me@x.com" and "me@x.com" register as two accounts. Lowercasing here,
    once, in the type every auth request (and scripts/reset_password.py) uses,
    replaces the `.lower()` that used to be repeated at every call site - one
    forgotten one would have been a second, differently-cased account.

    Also rejects a one-letter top-level domain ("me@x.c"), which EmailStr
    accepts but no real TLD is.
    """
    value = value.lower()
    tld = value.rsplit(".", 1)[-1]
    if len(tld) < 2:
        raise ValueError("The part after the last dot in the domain is too short to be a real domain")
    return value


NormalizedEmail = Annotated[EmailStr, AfterValidator(normalize_email)]

# The fixed set of security questions offered at registration (see RegisterIn) and
# checked at self-service recovery time (see ForgotPasswordLookupOut /
# ResetBySecurityAnswerIn). A short, curated list - not free text - so there's a
# fixed, known vocabulary to reason about, the same way EMAIL_FEATURES_ENABLED's
# on/off states are a fixed pair rather than open-ended config. Exposed to the
# frontend via GET /auth/config (AuthConfigOut.security_questions) rather than
# hardcoded a second time in TypeScript, so the dropdown can never drift from what
# the backend will actually accept.
SECURITY_QUESTIONS: tuple[str, ...] = (
    "What was your first pet's name?",
    "What city were you born in?",
    "What's your favorite book?",
    "What was your childhood nickname?",
)


def _validate_security_question(value: str) -> str:
    if value not in SECURITY_QUESTIONS:
        raise ValueError(f"security_question must be one of: {', '.join(SECURITY_QUESTIONS)}")
    return value


SecurityQuestion = Annotated[str, AfterValidator(_validate_security_question)]


def normalize_security_answer(value: str) -> str:
    """Trimmed and lowercased before hashing (at registration) or checking (at
    reset), the same reasoning as normalize_email above: the person typing an
    answer back weeks or months later has no way to know or remember whether they
    originally typed "Fluffy", "fluffy", or " fluffy " - only the letters should
    have to match, not incidental case or whitespace.
    """
    value = value.strip().lower()
    if not value:
        raise ValueError("must not be blank")
    return value


# max_length=200, not 72 like NewPassword: an answer ("What's your favorite
# book?") can legitimately run longer than a password is expected to, and there's
# no reason to refuse a long-but-real answer just because it's long. It's still
# hashed with the same bcrypt as a password, though, which only ever looks at the
# first 72 *bytes* - two different long answers sharing that prefix would hash
# identically past it, the same caveat NewPassword documents, just less likely to
# bite in practice given the shorter, more specific answers this field expects.
SecurityAnswer = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(normalize_security_answer)]

# max_length=72: bcrypt only ever looks at a password's first 72 *bytes* - two
# passwords sharing that prefix would hash identically past it. Rejecting anything
# longer up front is a clearer story than silently truncating. One definition,
# shared by registration, the emailed-link reset, and scripts/reset_password.py, so
# an admin-set password can never be one the app itself would have refused.
NewPassword = Annotated[str, Field(min_length=8, max_length=72)]


class RegisterIn(BaseModel):
    email: NormalizedEmail
    password: NewPassword
    name: str = Field(max_length=80)
    # Both required - registering without setting up self-service recovery would
    # just be creating tomorrow's "no security question" account (see User's
    # docstring in models.py for what that means: no self-serve reset, an admin
    # has to run scripts/reset_password.py instead).
    security_question: SecurityQuestion
    security_answer: SecurityAnswer

    _clean = field_validator("name")(_clean_name)


class RegisterOut(BaseModel):
    """No JWT here - registering never logs you in by itself. With email features
    on, the account can't sign in until its email is verified, so there is no
    session yet to hand back; with them off it can sign in immediately, but that's
    still a separate POST /auth/login (the frontend chains the two), keeping this
    response the same shape in both modes."""

    email: str
    message: str
    # Whether the account still has to be verified by email before it can sign in.
    # False when EMAIL_FEATURES_ENABLED is off: the account is already usable, and
    # the frontend signs the person straight in instead of showing "check your inbox".
    verification_required: bool


class VerifyEmailIn(BaseModel):
    token: str


class ResendVerificationIn(BaseModel):
    email: NormalizedEmail


class LoginIn(BaseModel):
    email: NormalizedEmail
    password: str = Field(min_length=1, max_length=72)  # the real check is the hash match


class ForgotPasswordIn(BaseModel):
    email: NormalizedEmail


class ForgotPasswordLookupIn(BaseModel):
    """POST /auth/forgot-password/lookup - step 1 of the security-question reset,
    independent of EMAIL_FEATURES_ENABLED (see routers/auth.py)."""

    email: NormalizedEmail


class SecurityQuestionOut(BaseModel):
    security_question: str


class ResetBySecurityAnswerIn(BaseModel):
    """POST /auth/forgot-password/reset - step 2: prove you know the answer, set a
    new password. security_answer is normalized the same way it was at
    registration (schemas/auth.py's SecurityAnswer), so casing/whitespace can't
    cause a false mismatch."""

    email: NormalizedEmail
    security_answer: SecurityAnswer
    new_password: NewPassword


class ResetPasswordIn(BaseModel):
    token: str
    new_password: NewPassword


class MessageOut(BaseModel):
    """Every "we can't tell you whether that worked" response (forgot-password,
    resend-verification) and a couple of plain confirmations (verify-email,
    reset-password, logout) share this one shape."""

    message: str


class MeOut(ORMModel):
    """The caller's own account. Distinct from schemas/common.py's UserOut (which
    is what *other* members see about someone - id/name/avatar_url only): email and
    email_verified are private account details, not club-visible data."""

    id: int
    email: str
    name: str
    avatar_url: str | None
    email_verified: bool
    created_at: datetime


class AuthConfigOut(BaseModel):
    """What the frontend needs to know about how this server is set up, so it
    doesn't hardcode it (see GET /auth/config)."""

    email_features_enabled: bool
    # The exact, ordered list RegisterIn will actually accept for
    # security_question - see SECURITY_QUESTIONS above. Read by the register
    # page's dropdown, so it can never drift from what the backend enforces.
    security_questions: list[str]
