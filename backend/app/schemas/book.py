from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel


class BookCreate(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    author: str = Field(min_length=1, max_length=500)
    cover_url: str | None = Field(default=None, max_length=500)
    total_pages: int | None = Field(default=None, gt=0)
    open_library_id: str | None = Field(default=None, max_length=64)

    @field_validator("title", "author")
    @classmethod
    def strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    @field_validator("cover_url")
    @classmethod
    def http_url_only(cls, v: str | None) -> str | None:
        # The URL ends up in an <img src>; refuse anything that isn't plain http(s).
        if v is not None and not v.startswith(("http://", "https://")):
            raise ValueError("must be an http(s) URL")
        return v


class BookUpdate(BaseModel):
    """Fill in a page count after the fact (e.g. a nomination made without one).

    Deliberately just total_pages, not a general-purpose edit: title/author/cover
    are shared catalogue data other picks may already be showing, so letting any
    member rewrite them here would be a bigger change than this route is for.
    """

    total_pages: int = Field(gt=0)


class BookOut(ORMModel):
    id: int
    title: str
    author: str
    cover_url: str | None
    total_pages: int | None
    open_library_id: str | None


class BookCandidate(BaseModel):
    """One Open Library search hit. Not a DB row: the user picks one and the
    frontend then POSTs it to /books to create the real record."""

    open_library_id: str
    title: str
    author: str
    cover_url: str | None
    total_pages: int | None
