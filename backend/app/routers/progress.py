"""Per-member reading progress, rating and notes for a pick - and the check that
decides when a pick, as a whole, is done.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import and_, delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.deps import DB, CurrentUser, MemberPick
from app.models import BookPick, GroupMember, MemberProgress, PickStatus, User
from app.schemas.common import UserOut
from app.schemas.progress import MemberProgressOut, ProgressUpsert

router = APIRouter(prefix="/picks/{pick_id}/progress", tags=["progress"])


# ---------------------------------------------------------------------------
# WHEN DOES A PICK MOVE FROM "CURRENT" TO "PAST"?
#
# Not by anyone clicking a group-wide "mark as finished" button (there isn't
# one anymore) - a pick finishes itself, automatically, the moment every current
# member of the group has set finished=true on their own MemberProgress row for
# that specific pick.
#
# Two things worth being deliberate about:
#  * Scoped to one pick_id. A group can have several current picks at once (see
#    models.py's BookPick), each read at its own pace, so this only ever looks at
#    membership and progress for the single pick that just changed - never "the"
#    group's progress, which wouldn't mean anything anymore.
#  * Membership is read fresh every time, not from a snapshot taken when the pick
#    started. If someone joins a group partway through a book everyone else has
#    already finished, the pick stays "current" until the new member finishes it
#    too (or forever, if they never do) - there is no list of "the members this
#    pick needs" fixed at creation time to fall out of date.
# ---------------------------------------------------------------------------
def _complete_pick_if_everyone_finished(db: Session, pick: BookPick) -> None:
    if pick.status != PickStatus.CURRENT:
        return  # already past (or, in principle, still just nominated)

    member_ids = list(db.scalars(select(GroupMember.user_id).where(GroupMember.group_id == pick.group_id)))
    if not member_ids:
        return  # no one to wait on (shouldn't happen - a pick's group always has its creator)

    finished_count = db.scalar(
        select(func.count())
        .select_from(MemberProgress)
        .where(
            MemberProgress.pick_id == pick.id,
            MemberProgress.user_id.in_(member_ids),
            MemberProgress.finished.is_(True),
        )
    )
    if finished_count == len(member_ids):
        pick.status = PickStatus.PAST
        pick.finished_at = datetime.now(UTC)


def _to_out(user: User, progress: MemberProgress | None) -> MemberProgressOut:
    return MemberProgressOut(
        user=UserOut.model_validate(user),
        current_page=progress.current_page if progress else 0,
        rating=progress.rating if progress else None,
        thoughts_note=progress.thoughts_note if progress else "",
        finished=progress.finished if progress else False,
        finished_at=progress.finished_at if progress else None,
        updated_at=progress.updated_at if progress else None,
    )


@router.get("", response_model=list[MemberProgressOut])
def get_all_progress(pick: MemberPick, db: DB) -> list[MemberProgressOut]:
    """Every group member's progress on this pick, including members with none yet.

    This starts from the group's member list and LEFT JOINs progress onto it, rather
    than just reading MemberProgress rows. That way the dashboard always shows one
    bar per member (at page 0, not finished) even before they've reported anything,
    instead of silently omitting people who haven't started.
    """
    rows = db.execute(
        select(User, MemberProgress)
        .join(GroupMember, GroupMember.user_id == User.id)
        .outerjoin(
            MemberProgress,
            and_(MemberProgress.user_id == User.id, MemberProgress.pick_id == pick.id),
        )
        .where(GroupMember.group_id == pick.group_id)
        .order_by(GroupMember.joined_at, User.id)
    ).all()

    return [_to_out(user, progress) for user, progress in rows]


@router.put("", response_model=MemberProgressOut)
def upsert_my_progress(
    pick: MemberPick, body: ProgressUpsert, user: CurrentUser, db: DB
) -> MemberProgressOut:
    """Create or update *the caller's own* progress row for this pick.

    There is no user id in the URL on purpose: you can only ever edit your own row.

    Partial semantics: fields you leave out are unchanged; `"rating": null` clears
    it. Allowed on past picks too, since people rate a book after the club has
    moved on (and after this pick has already finished, setting `finished` here
    can no longer un-finish it group-wide - see the completion check above, which
    only ever moves a pick forward, current -> past, never the reverse).
    """
    sent = body.model_fields_set

    if body.current_page is not None:
        total = pick.book.total_pages
        if total is not None and body.current_page > total:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"current_page cannot exceed the book's {total} pages",
            )

    updates = {field: getattr(body, field) for field in sent}
    if "finished" in sent:
        # Stamp (or clear) finished_at ourselves - the client only ever says
        # true/false, never picks the timestamp.
        updates["finished_at"] = datetime.now(UTC) if body.finished else None

    # A single INSERT ... ON CONFLICT DO UPDATE is atomic, so two requests from the
    # same member can't both pass a "does a row exist?" check and then collide, which
    # a select-then-insert upsert would allow. Postgres-specific, and we are on Postgres.
    statement = (
        pg_insert(MemberProgress)
        .values(pick_id=pick.id, user_id=user.id, **updates)
        .on_conflict_do_update(
            constraint="uq_member_progress_pick_user",
            # Only the fields that were sent, plus a bumped timestamp. (ORM onupdate
            # hooks don't run for Core upserts, hence setting updated_at explicitly.)
            set_={**updates, "updated_at": func.now()},
        )
        .returning(MemberProgress)
    )
    progress = db.execute(statement).scalar_one()

    if "finished" in sent and body.finished:
        _complete_pick_if_everyone_finished(db, pick)

    db.commit()
    return _to_out(user, progress)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_progress(pick: MemberPick, user: CurrentUser, db: DB) -> None:
    """Delete *the caller's own* progress row for this pick, resetting their card
    back to "hasn't started yet". Scoped to user.id from CurrentUser (the X-User-Id
    header), never a client-supplied id in the body - same rule as every other
    "my own thing" write in this app - so this can only ever delete the caller's
    own row, never anyone else's.

    This does not touch any other member's progress, and it does not re-run (or
    reverse) the current -> past completion check: that check only ever moves a
    pick forward (see _complete_pick_if_everyone_finished above), and a pick that
    has already gone "past" stays past even if a member who'd finished it deletes
    their row afterwards - the same "finishing again doesn't reopen it" direction
    the completion check already takes, just from the other end. For a still-
    *current* pick, though, deleting a finished=true row does immediately drop that
    member out of the "X of Y finished" count: GET .../progress LEFT JOINs from
    group membership, so a member with no progress row simply reads as
    finished=false, page 0, with no extra bookkeeping needed here.
    """
    db.execute(
        delete(MemberProgress).where(MemberProgress.pick_id == pick.id, MemberProgress.user_id == user.id)
    )
    db.commit()
