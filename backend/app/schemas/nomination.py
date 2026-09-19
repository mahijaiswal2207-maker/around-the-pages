from pydantic import BaseModel

from app.schemas.book import BookOut
from app.schemas.common import UserOut


class NominationCreate(BaseModel):
    book_id: int


class NominationOut(BaseModel):
    id: int
    group_id: int
    book: BookOut
    nominated_by: int
    nominator: UserOut
    vote_count: int
    # Whether the *requesting* user has voted, so the UI can render Vote vs Unvote.
    has_voted: bool
