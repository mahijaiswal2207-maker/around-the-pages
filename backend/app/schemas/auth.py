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
