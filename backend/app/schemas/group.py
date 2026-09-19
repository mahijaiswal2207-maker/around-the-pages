from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel, UserOut


def _clean_name(value: str) -> str:
    value = " ".join(value.split())  # trim + collapse inner whitespace
    if not value:
        raise ValueError("must not be blank")
    return value


class GroupCreate(BaseModel):
    name: str = Field(max_length=120)

    _clean = field_validator("name")(_clean_name)


class GroupOut(ORMModel):
    id: int
    name: str
    invite_code: str


class JoinRequest(BaseModel):
    name: str = Field(max_length=80)

    _clean = field_validator("name")(_clean_name)


class JoinResponse(BaseModel):
    """What the client stores in localStorage after joining."""

    user_id: int
    group_id: int
    name: str
    group_name: str
    invite_code: str
    # True when this name already belonged to a member and we handed back the
    # existing identity (e.g. rejoining from a new browser) instead of a new one.
    rejoined: bool


class MemberOut(ORMModel):
    user: UserOut
    joined_at: datetime
