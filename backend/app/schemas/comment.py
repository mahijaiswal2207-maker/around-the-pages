from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import UserOut


class CommentCreate(BaseModel):
    content: str = Field(max_length=5000)
    spoiler_flag: bool = False

    @field_validator("content")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


class CommentOut(BaseModel):
    id: int
    pick_id: int
    user: UserOut
    # None when the comment is gated for the requesting viewer. The text is
    # withheld by the server (not just blurred by the UI) so a gated spoiler
    # never reaches a reader who hasn't asked for it.
    content: str | None
    created_at: datetime
    spoiler_flag: bool
    author_page_at_post: int
    is_gated: bool
