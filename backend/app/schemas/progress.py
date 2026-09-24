from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import UserOut


class ProgressUpsert(BaseModel):
    """Partial upsert. Omitted fields keep their stored value; an explicit
    `"rating": null` clears the rating. The route uses `model_fields_set` to tell
    "omitted" from "null", which a plain `= None` default can't express."""

    current_page: int | None = Field(default=None, ge=0)
    rating: int | None = Field(default=None, ge=1, le=5)
    thoughts_note: str | None = Field(default=None, max_length=5000)
    # "I finished reading this" - independent of current_page (which might be
    # unset, approximate, or capped by an unknown total_pages) and of every other
    # member's own finished flag. Sending true is what the route checks against
    # the rest of the group to decide whether the pick as a whole is done; sending
    # false clears it back (see routers/progress.py for exactly what each does).
    finished: bool | None = Field(default=None)

    @field_validator("current_page", "thoughts_note", "finished")
    @classmethod
    def not_null_if_sent(cls, v, info):
        # current_page, thoughts_note and finished are all non-nullable columns,
        # so an explicit null for any of them is a client error, not something to
        # silently ignore.
        if v is None:
            raise ValueError(f"{info.field_name} cannot be null")
        return v


class MemberProgressOut(BaseModel):
    """One member's standing on a pick. Members who haven't reported anything
    yet still appear, with page 0 and no rating (`updated_at` is null)."""

    user: UserOut
    current_page: int
    rating: int | None
    thoughts_note: str
    finished: bool
    finished_at: datetime | None
    updated_at: datetime | None
