from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import UserOut


class HighlightCreate(BaseModel):
    # Set once Cloudinary has already accepted the upload - see
    # app/routers/uploads.py and app/services/cloudinary.py for the signed
    # direct-upload flow this URL comes out of.
    image_url: str = Field(max_length=1000)
    caption: str | None = Field(default=None, max_length=2000)
    page_number: int | None = Field(default=None, gt=0)

    @field_validator("image_url")
    @classmethod
    def http_url_only(cls, v: str) -> str:
        # Same rule as Book.cover_url: this ends up in an <img src>.
        if not v.startswith(("http://", "https://")):
            raise ValueError("must be an http(s) URL")
        return v

    @field_validator("caption")
    @classmethod
    def blank_caption_is_no_caption(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


class HighlightOut(BaseModel):
    id: int
    pick_id: int
    user: UserOut
    image_url: str
    caption: str | None
    page_number: int | None
    created_at: datetime
