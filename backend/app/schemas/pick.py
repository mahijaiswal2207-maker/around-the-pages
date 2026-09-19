from datetime import datetime

from pydantic import AwareDatetime, BaseModel

from app.models import PickStatus
from app.schemas.book import BookOut
from app.schemas.common import ORMModel

# Inputs use AwareDatetime (must carry a timezone) so we never compare naive and
# aware datetimes when checking finished_at >= started_at.


class PickCreate(BaseModel):
    book_id: int
    status: PickStatus = PickStatus.CURRENT
    # Defaults to "now" when the pick is created as current and this is omitted.
    started_at: AwareDatetime | None = None
    finished_at: AwareDatetime | None = None


class PickUpdate(BaseModel):
    """Partial update: only fields the client actually sent are applied, which is
    how a client can explicitly clear a date by sending null."""

    status: PickStatus | None = None
    started_at: AwareDatetime | None = None
    finished_at: AwareDatetime | None = None


class PickOut(ORMModel):
    id: int
    group_id: int
    status: PickStatus
    started_at: datetime | None
    finished_at: datetime | None
    book: BookOut
