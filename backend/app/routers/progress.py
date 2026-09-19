"""Per-member reading progress, rating and notes for a pick."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.deps import DB, CurrentUser, MemberPick
from app.models import GroupMember, MemberProgress, User
from app.schemas.common import UserOut
from app.schemas.progress import MemberProgressOut, ProgressUpsert

router = APIRouter(prefix="/picks/{pick_id}/progress", tags=["progress"])


@router.get("", response_model=list[MemberProgressOut])
def get_all_progress(pick: MemberPick, db: DB) -> list[MemberProgressOut]:
    """Every group member's progress on this pick, including members with none yet.

    This starts from the group's member list and LEFT JOINs progress onto it, rather
    than just reading MemberProgress rows. That way the dashboard always shows one
    bar per member (at page 0) even before they've reported anything, instead of
    silently omitting people who haven't started.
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

    return [
        MemberProgressOut(
            user=UserOut.model_validate(user),
            current_page=progress.current_page if progress else 0,
            rating=progress.rating if progress else None,
            thoughts_note=progress.thoughts_note if progress else "",
            updated_at=progress.updated_at if progress else None,
        )
        for user, progress in rows
    ]


@router.put("", response_model=MemberProgressOut)
def upsert_my_progress(
    pick: MemberPick, body: ProgressUpsert, user: CurrentUser, db: DB
) -> MemberProgressOut:
    """Create or update *the caller's own* progress row for this pick.

    There is no user id in the URL on purpose: you can only ever edit your own row.

    Partial semantics: fields you leave out are unchanged; `"rating": null` clears it.
    Allowed on past picks too, since people rate a book after the club has moved on.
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
    db.commit()

    return MemberProgressOut(
        user=UserOut.model_validate(user),
        current_page=progress.current_page,
        rating=progress.rating,
        thoughts_note=progress.thoughts_note,
        updated_at=progress.updated_at,
    )
