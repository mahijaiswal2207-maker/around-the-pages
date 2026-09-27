from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel, UserOut, _clean_name


class GroupCreate(BaseModel):
    name: str = Field(max_length=120)

    _clean = field_validator("name")(_clean_name)


class GroupOut(ORMModel):
    id: int
    name: str
    invite_code: str


class MemberOut(ORMModel):
    user: UserOut
    joined_at: datetime
