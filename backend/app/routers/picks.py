"""Book picks: what a group is reading now, has read, or has lined up."""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import DB, MemberGroup, MemberPick
from app.models import Book, BookPick, PickStatus
from app.schemas.pick import PickCreate, PickOut, PickUpdate

# Two routers because the URLs differ in shape: collection routes hang off a group
# (/groups/{id}/picks) while item routes are addressed directly (/picks/{id}).
group_router = APIRouter(prefix="/groups/{group_id}/picks", tags=["picks"])
router = APIRouter(prefix="/picks", tags=["picks"])

_ONE_CURRENT = "This group already has a current pick. Mark it as past first."


def _has_current(db: Session, group_id: int, *, excluding: int | None = None) -> bool:
    query = select(BookPick.id).where(
        BookPick.group_id == group_id, BookPick.status == PickStatus.CURRENT
    )
    if excluding is not None:
        query = query.where(BookPick.id != excluding)
    return db.scalar(query) is not None


def _commit_or_409(db: Session) -> None:
    """Commit, translating a violation of the one-current-pick-per-group index into 409.

    The friendly pre-check in each route covers the normal case; this catches two
    requests racing past that check, which only the database index can settle.
    """
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_book_picks_one_current_per_group" in str(exc.orig):
            raise HTTPException(status.HTTP_409_CONFLICT, _ONE_CURRENT) from exc
        raise


@group_router.post("", response_model=PickOut, status_code=status.HTTP_201_CREATED)
def create_pick(group: MemberGroup, body: PickCreate, db: DB) -> BookPick:
    if db.get(Book, body.book_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Book not found")
    if body.status == PickStatus.CURRENT and _has_current(db, group.id):
        raise HTTPException(status.HTTP_409_CONFLICT, _ONE_CURRENT)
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
    _commit_or_409(db)
    return pick


@group_router.get("", response_model=list[PickOut])
def list_picks(
    group: MemberGroup,
    db: DB,
    status_filter: PickStatus | None = Query(default=None, alias="status"),
) -> list[BookPick]:
    """List a group's picks, optionally only one status (?status=current|past|nominated).

    Newest activity first, so the History page gets most-recently-finished on top.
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
    """Change a pick's status and/or dates (e.g. mark the current book as finished)."""
    sent = body.model_fields_set  # only touch what the client actually sent

    if "status" in sent:
        if body.status is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "status cannot be null")
        if (
            body.status == PickStatus.CURRENT
            and pick.status != PickStatus.CURRENT
            and _has_current(db, pick.group_id, excluding=pick.id)
        ):
            raise HTTPException(status.HTTP_409_CONFLICT, _ONE_CURRENT)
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
    _commit_or_409(db)
    return pick


def _check_dates(started_at: datetime | None, finished_at: datetime | None) -> None:
    if started_at and finished_at and finished_at < started_at:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "finished_at cannot be before started_at"
        )
