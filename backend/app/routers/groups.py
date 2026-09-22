"""Groups and the password-less join flow. See app/deps.py for why there is no auth."""

import secrets

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app.deps import DB, MemberGroup
from app.models import Group, GroupMember, User
from app.schemas.group import GroupCreate, GroupOut, JoinRequest, JoinResponse, MemberOut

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
def create_group(body: GroupCreate, db: DB) -> Group:
    """Create a group with a freshly generated invite code.

    Deliberately unauthenticated: there are no users yet at this point. The creator
    then joins their own group through the normal join route like everyone else.

    Group names are unique, case-insensitively: this friendly pre-check catches the
    common case, and the database's own `uq_groups_name_lower` index (see
    app/models.py) is the race-proof backstop if two people submit the same name at
    the same moment. Names being unique is also what makes the "forgot invite code"
    lookup below safe: without it, looking a group up by name could return the wrong
    one, or several.
    """
    exists = db.scalar(select(Group.id).where(func.lower(Group.name) == body.name.lower()))
    if exists is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, _NAME_TAKEN)

    group = Group(name=body.name, invite_code=_generate_invite_code(db))
    db.add(group)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_groups_name_lower" in str(exc.orig):
            raise HTTPException(status.HTTP_409_CONFLICT, _NAME_TAKEN) from exc
        raise
    return group


_NO_MATCH = "No matching member found. Check the group name and your name, then try again."


# Declared before "/{invite_code}" so "lookup" is never parsed as an invite code.
@router.get("/lookup", response_model=GroupOut)
def lookup_invite_code(
    db: DB,
    group_name: str = Query(min_length=1, max_length=120),
    member_name: str = Query(min_length=1, max_length=80),
) -> Group:
    """"Forgot your invite code?" recovery: group name + your name -> the group (and
    its invite_code, which is what the join screen actually wants).

    Matching the group by name exactly (case-insensitively) only became safe once
    group names were made unique (see the 0002 migration and create_group above);
    before that, two groups could share a name and this could return the wrong one.

    Both failure cases - no such group, or that name isn't a member of it - return
    the same generic message. Distinguishing them would let someone probe which
    group names exist by trying member names against them.
    """
    group = db.scalar(select(Group).where(func.lower(Group.name) == group_name.strip().lower()))
    is_member = group is not None and db.scalar(
        select(GroupMember.user_id)
        .join(User, User.id == GroupMember.user_id)
        .where(GroupMember.group_id == group.id, func.lower(User.name) == member_name.strip().lower())
    ) is not None

    if not is_member:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NO_MATCH)
    return group


@router.get("/{invite_code}", response_model=GroupOut)
def get_group_by_invite_code(invite_code: str, db: DB) -> Group:
    """Look up a group by its invite code (lets the join screen show "Join <name>?")."""
    group = db.scalar(select(Group).where(Group.invite_code == _normalise_code(invite_code)))
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No group with that invite code")
    return group


@router.post("/{invite_code}/join", response_model=JoinResponse)
def join_group(invite_code: str, body: JoinRequest, db: DB) -> JoinResponse:
    """Join a group by invite code + display name. No password.

    - New name in this group  -> create a User + GroupMember, return the new user_id.
    - Name already in group   -> return that *existing* user_id instead of a duplicate.

    The second case is what lets someone get back in from a new phone or after
    clearing their browser storage: they just type the same name again. The cost
    is that anyone holding the invite code can "become" any existing member by
    typing their name. That's the deliberate no-auth trade-off described in
    app/deps.py; it is acceptable for a private club, not for a public app.
    """
    # FOR UPDATE locks the group row for this transaction, so two simultaneous joins
    # with the same name serialise and the second one finds the first's user
    # (there is no DB-level unique constraint on name-within-group to catch it).
    group = db.scalar(
        select(Group)
        .where(Group.invite_code == _normalise_code(invite_code))
        .with_for_update()
    )
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No group with that invite code")

    existing = db.scalar(
        select(User)
        .join(GroupMember, GroupMember.user_id == User.id)
        .where(GroupMember.group_id == group.id, func.lower(User.name) == body.name.lower())
    )
    rejoined = existing is not None
    user = existing
    if user is None:
        user = User(name=body.name)
        db.add(user)
        db.flush()  # assigns user.id
        db.add(GroupMember(group_id=group.id, user_id=user.id))
    db.commit()

    return JoinResponse(
        user_id=user.id,
        group_id=group.id,
        name=user.name,
        group_name=group.name,
        invite_code=group.invite_code,
        rejoined=rejoined,
    )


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
