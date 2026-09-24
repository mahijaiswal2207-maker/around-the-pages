"""Nominations and votes: how the group decides what to read next."""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.deps import DB, CurrentUser, MemberGroup, MemberNomination
from app.models import Book, BookPick, Nomination, PickStatus, Vote
from app.schemas.nomination import NominationCreate, NominationOut
from app.schemas.pick import PickOut

group_router = APIRouter(prefix="/groups/{group_id}/nominations", tags=["nominations"])
router = APIRouter(prefix="/nominations", tags=["nominations"])


def _to_out(nomination: Nomination, viewer_id: int) -> NominationOut:
    # Counting in Python over the eagerly-loaded votes keeps the query simple, and a
    # club's ballot is a handful of rows. (At real scale you'd COUNT in SQL instead.)
    return NominationOut(
        id=nomination.id,
        group_id=nomination.group_id,
        book=nomination.book,
        nominated_by=nomination.nominated_by,
        nominator=nomination.nominator,
        vote_count=len(nomination.votes),
        has_voted=any(v.user_id == viewer_id for v in nomination.votes),
    )


def _load(db, nomination_id: int) -> Nomination:
    """Re-read a nomination with its votes/nominator loaded (after a vote changed them)."""
    db.expire_all()
    return db.scalars(
        select(Nomination)
        .where(Nomination.id == nomination_id)
        .options(selectinload(Nomination.votes), selectinload(Nomination.nominator))
    ).unique().one()


@group_router.post("", response_model=NominationOut, status_code=status.HTTP_201_CREATED)
def nominate_book(
    group: MemberGroup, body: NominationCreate, user: CurrentUser, db: DB
) -> NominationOut:
    if db.get(Book, body.book_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Book not found")

    nomination = Nomination(group_id=group.id, book_id=body.book_id, nominated_by=user.id)
    db.add(nomination)
    try:
        db.commit()
    except IntegrityError as exc:  # uq_nominations_group_book
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "That book is already nominated"
        ) from exc
    return _to_out(_load(db, nomination.id), user.id)


@group_router.get("", response_model=list[NominationOut])
def list_nominations(group: MemberGroup, user: CurrentUser, db: DB) -> list[NominationOut]:
    """The ballot: most votes first, ties broken by who was nominated first."""
    nominations = db.scalars(
        select(Nomination)
        .where(Nomination.group_id == group.id)
        .options(selectinload(Nomination.votes), selectinload(Nomination.nominator))
    ).unique()
    out = [_to_out(n, user.id) for n in nominations]
    out.sort(key=lambda n: (-n.vote_count, n.id))
    return out


@router.put("/{nomination_id}/vote", response_model=NominationOut)
def cast_vote(nomination: MemberNomination, user: CurrentUser, db: DB) -> NominationOut:
    """Vote for a nomination. Idempotent: voting twice still leaves exactly one vote.

    "One vote per user per nomination" is enforced by the votes table's composite
    primary key; ON CONFLICT DO NOTHING turns a repeat (or a double-click race) into
    a harmless no-op rather than an error.
    """
    db.execute(
        pg_insert(Vote)
        .values(nomination_id=nomination.id, user_id=user.id)
        .on_conflict_do_nothing()
    )
    db.commit()
    return _to_out(_load(db, nomination.id), user.id)


@router.delete("/{nomination_id}/vote", response_model=NominationOut)
def remove_vote(nomination: MemberNomination, user: CurrentUser, db: DB) -> NominationOut:
    """Withdraw your vote. Idempotent: removing a vote you never cast is fine."""
    db.execute(
        delete(Vote).where(Vote.nomination_id == nomination.id, Vote.user_id == user.id)
    )
    db.commit()
    return _to_out(_load(db, nomination.id), user.id)


@router.delete("/{nomination_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_nomination(nomination: MemberNomination, db: DB) -> None:
    """Withdraw a nomination outright, not just your own vote - any member (not only
    its original nominator) can pull it off the ballot, matching this app's existing
    low-friction, no-ownership model (the same reasoning routers/picks.py's
    delete_pick uses for deleting a whole pick). Its votes go with it via the
    ORM-level cascade already declared on Nomination.votes in models.py - the same
    cascade promote_nomination already relies on when a nomination wins and gets
    removed the other way.
    """
    db.delete(nomination)
    db.commit()


@router.post("/{nomination_id}/promote", response_model=PickOut, status_code=status.HTTP_201_CREATED)
def promote_nomination(nomination: MemberNomination, db: DB) -> BookPick:
    """Start reading a nominated book: add it to the group's current picks.

    Not in the original route list, but without it voting has no outcome: the ballot
    would fill up and nothing could ever turn a winner into a current book. It
    creates the pick and removes the nomination (and its votes) in ONE transaction,
    so a failure can't leave the book both "current" and still on the ballot.

    A group can be reading any number of books at once (no "one current pick"
    rule - see models.py's BookPick), so this never touches any other pick: no
    check, no conflict, nothing else changes status.
    """
    pick = BookPick(
        group_id=nomination.group_id,
        book_id=nomination.book_id,
        status=PickStatus.CURRENT,
        started_at=datetime.now(UTC),
    )
    db.add(pick)
    db.delete(nomination)  # votes go with it via the ORM cascade
    db.commit()
    return pick
