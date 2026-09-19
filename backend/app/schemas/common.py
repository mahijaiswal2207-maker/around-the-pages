"""Schemas shared by several routers."""

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    """Base for response schemas built straight from SQLAlchemy objects."""

    model_config = ConfigDict(from_attributes=True)


class UserOut(ORMModel):
    id: int
    name: str
    avatar_url: str | None = None
