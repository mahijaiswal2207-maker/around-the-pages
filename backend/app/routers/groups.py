"""Groups: creating one, joining one by invite code, and listing which ones the
signed-in caller belongs to. See app/deps.py for how "signed in" is established.
"""

import secrets

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app.deps import DB, CurrentUser, MemberGroup
from app.models import Group, GroupMember
from app.schemas.group import GroupCreate, GroupOut, MemberOut

router = APIRouter(prefix="/groups", tags=["groups"])

# No 0/O/1/I/L: invite codes get read aloud and typed by hand.
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_CODE_LENGTH = 8


def _generate_invite_code(db) -> str:
    # `secrets` (not `random`) because the code is the only thing keeping strangers
    # out of a group, so it must not be guessable. 31^8 ≈ 8.5e11 possibilities.
    while True:
        code = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LENGTH))
        # The unique index is the real guarantee; this check just avoids a retry loop
        # on an error in the (astronomically unlikely) event of a collision.
        if db.scalar(select(Group.id).where(Group.invite_code == code)) is None:
            return code


def _normalise_code(code: str) -> str:
    return code.strip().upper()


_NAME_TAKEN = "This group name is already taken, please choose another"


@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
def create_group(body: GroupCreate, user: CurrentUser, db: DB) -> Group:
    """Create a group with a freshly generated invite code, and add the caller as
    its first member in the same request. Requires being signed in (unlike the old
    passwordless version of this route): by the time anyone reaches this screen in
    the new flow they already registered and verified a real account, so there's
    no "create it anonymously, then join it like everyone else" two-step anymore -
    we already know exactly who's creating it.

    Group names are unique, case-insensitively: this friendly pre-check catches the
    common case, and the database's own `uq_groups_name_lower` index (see
    app/models.py) is the race-proof backstop if two people submit the same name at
    the same moment.
    """
    exists = db.scalar(select(Group.id).where(func.lower(Group.name) == body.name.lower()))
    if exists is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, _NAME_TAKEN)

    group = Group(name=body.name, invite_code=_generate_invite_code(db))
    db.add(group)
    try:
        db.flush()  # assigns group.id, and surfaces a name collision before we add a member
    except IntegrityError as exc:
        db.rollback()
        if "uq_groups_name_lower" in str(exc.orig):
            raise HTTPException(status.HTTP_409_CONFLICT, _NAME_TAKEN) from exc
        raise
    db.add(GroupMember(group_id=group.id, user_id=user.id))
    db.commit()
    return group


# Declared before "/{invite_code}" so "mine" is never parsed as an invite code.
@router.get("/mine", response_model=list[GroupOut])
def list_my_groups(user: CurrentUser, db: DB) -> list[Group]:
    """Every group the caller belongs to, most-recently-joined first. This is what
    replaced the old "forgot your invite code?" name-lookup (see git history /
    docs/BUILD_NOTES.md): a signed-in user doesn't need to remember a club name or
    guess at capitalization to find their invite code anymore, they can just list
    every club they're actually in. It's also what the post-login frontend gate
    checks to decide whether to show a "join a club" screen, skip straight to a
    solo club's Dashboard, or offer a switcher.
    """
    return list(
        db.scalars(
            select(Group)
            .join(GroupMember, GroupMember.group_id == Group.id)
            .where(GroupMember.user_id == user.id)
            .order_by(GroupMember.joined_at.desc())
        )
    )


@router.get("/{invite_code}", response_model=GroupOut)
def get_group_by_invite_code(invite_code: str, user: CurrentUser, db: DB) -> Group:
    """Look up a group by its invite code (lets the join screen show "Join <name>?"
    before committing). Requires *some* signed-in caller, not membership of this
    particular group - same reasoning app/routers/books.py's router-level
    dependency uses for its shared catalogue data: the whole point is finding out
    about a group you might not be in yet.
    """
    group = db.scalar(select(Group).where(Group.invite_code == _normalise_code(invite_code)))
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No group with that invite code")
    return group


@router.post("/{invite_code}/join", response_model=GroupOut)
def join_group(invite_code: str, user: CurrentUser, db: DB) -> Group:
    """Join a group by invite code, linking the caller's real account to it.

    Idempotent: already a member -> this just returns the group, no error/no
    duplicate row (`ON CONFLICT DO NOTHING` on GroupMember's composite primary
    key - the same "let the database's own constraint make a repeat a harmless
    no-op" pattern routers/nominations.py's cast_vote already uses for a repeat
    vote). That means opening the same invite link twice, or a double-click,
    never needs special-casing on the frontend.
    """
    group = db.scalar(select(Group).where(Group.invite_code == _normalise_code(invite_code)))
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No group with that invite code")

    db.execute(pg_insert(GroupMember).values(group_id=group.id, user_id=user.id).on_conflict_do_nothing())
    db.commit()
    return group


@router.get("/{group_id}/members", response_model=list[MemberOut])
def list_members(group: MemberGroup, db: DB) -> list[GroupMember]:
    """Members of a group, in join order. Only members may see the roster."""
    return list(
        db.scalars(
            select(GroupMember)
            .where(GroupMember.group_id == group.id)
            .options(joinedload(GroupMember.user))
            .order_by(GroupMember.joined_at, GroupMember.user_id)
        )
    )
