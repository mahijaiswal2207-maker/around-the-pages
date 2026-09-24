"""Book picks: what a group is reading now, has read, or has lined up.

A group can have any number of picks with status "current" at once - there is no
"one current pick per group" rule here (there used to be, enforced by a database
index; it's gone, along with the application-level checks that backed it up). See
routers/progress.py for how a pick now moves from current to past: automatically,
once every member has marked themselves finished on that specific pick, not by any
group-wide action here.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select

from app.deps import DB, MemberGroup, MemberPick
from app.models import Book, BookPick, PickStatus
from app.schemas.pick import PickCreate, PickOut, PickUpdate

# Two routers because the URLs differ in shape: collection routes hang off a group
# (/groups/{id}/picks) while item routes are addressed directly (/picks/{id}).
group_router = APIRouter(prefix="/groups/{group_id}/picks", tags=["picks"])
router = APIRouter(prefix="/picks", tags=["picks"])


@group_router.post("", response_model=PickOut, status_code=status.HTTP_201_CREATED)
def create_pick(group: MemberGroup, body: PickCreate, db: DB) -> BookPick:
    if db.get(Book, body.book_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Book not found")
    _check_dates(body.started_at, body.finished_at)

    pick = BookPick(
        group_id=group.id,
        book_id=body.book_id,
        status=body.status,
        started_at=body.started_at,
        finished_at=body.finished_at,
    )
    # A book that is being read as of now has, by definition, been started now.
    if pick.status == PickStatus.CURRENT and pick.started_at is None:
        pick.started_at = datetime.now(UTC)
    db.add(pick)
    db.commit()
    return pick


@group_router.get("", response_model=list[PickOut])
def list_picks(
    group: MemberGroup,
    db: DB,
    status_filter: PickStatus | None = Query(default=None, alias="status"),
) -> list[BookPick]:
    """List a group's picks, optionally only one status (?status=current|past|nominated).

    With no filter or status=current, this can return several rows now (a group
    may be reading more than one book at once) - callers should never assume a
    single result. Newest activity first, so the History page gets
    most-recently-finished on top, and the Dashboard gets the most recently
    started current pick first too.
    """
    query = select(BookPick).where(BookPick.group_id == group.id)
    if status_filter is not None:
        query = query.where(BookPick.status == status_filter)
    query = query.order_by(
        func.coalesce(BookPick.finished_at, BookPick.started_at).desc().nulls_last(),
        BookPick.id.desc(),
    )
    return list(db.scalars(query).unique())  # unique(): the joined-eager Book load


@router.get("/{pick_id}", response_model=PickOut)
def get_pick(pick: MemberPick) -> BookPick:
    return pick


@router.patch("/{pick_id}", response_model=PickOut)
def update_pick(pick: MemberPick, body: PickUpdate, db: DB) -> BookPick:
    """Change a pick's status and/or dates directly.

    Nothing in the frontend calls this to move a pick from current to past
    anymore (see routers/progress.py's completion check for how that actually
    happens now) - this stays available as a general-purpose edit for the cases
    that check doesn't cover: correcting a start date, or setting up a pick's
    status by hand.
    """
    sent = body.model_fields_set  # only touch what the client actually sent

    if "status" in sent:
        if body.status is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "status cannot be null")
        pick.status = body.status
    for field in ("started_at", "finished_at"):
        if field in sent:
            setattr(pick, field, getattr(body, field))

    # Sensible defaults for the two transitions people actually make, so the client
    # doesn't have to send timestamps for the common "start"/"finish" clicks.
    if pick.status == PickStatus.PAST and pick.finished_at is None and "finished_at" not in sent:
        pick.finished_at = datetime.now(UTC)
    if pick.status == PickStatus.CURRENT and pick.started_at is None and "started_at" not in sent:
        pick.started_at = datetime.now(UTC)

    _check_dates(pick.started_at, pick.finished_at)
    db.commit()
    return pick


def _check_dates(started_at: datetime | None, finished_at: datetime | None) -> None:
    if started_at and finished_at and finished_at < started_at:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "finished_at cannot be before started_at"
        )
