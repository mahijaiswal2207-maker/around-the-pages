"""Schemas shared by several routers."""

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    """Base for response schemas built straight from SQLAlchemy objects."""

    model_config = ConfigDict(from_attributes=True)


class UserOut(ORMModel):
    id: int
    name: str
    avatar_url: str | None = None


def _clean_name(value: str) -> str:
    """Trim + collapse inner whitespace on a free-text name field. Shared by
    schemas/group.py's GroupCreate and schemas/auth.py's RegisterIn - a display
    name is a display name whether it's a club's or a person's."""
    value = " ".join(value.split())
    if not value:
        raise ValueError("must not be blank")
    return value
