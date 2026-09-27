from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import ORMModel, _clean_name


class RegisterIn(BaseModel):
    email: EmailStr
    # max_length=72: bcrypt only ever looks at a password's first 72 *bytes* - two
    # passwords sharing that prefix would hash identically past it. Rejecting
    # anything longer up front is a clearer story than silently truncating.
    password: str = Field(min_length=8, max_length=72)
    name: str = Field(max_length=80)

    _clean = field_validator("name")(_clean_name)


class RegisterOut(BaseModel):
    """No JWT here - registering doesn't log you in. See routers/auth.py: an
    account can't log in until its email is verified, so there is no session yet
    to hand back."""

    email: str
    message: str


class VerifyEmailIn(BaseModel):
    token: str


class ResendVerificationIn(BaseModel):
    email: EmailStr


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)  # the real check is the hash match


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=72)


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
