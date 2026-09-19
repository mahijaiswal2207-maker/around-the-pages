"""Groups and the password-less join flow. See app/deps.py for why there is no auth."""

import secrets

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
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


@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
def create_group(body: GroupCreate, db: DB) -> Group:
    """Create a group with a freshly generated invite code.

    Deliberately unauthenticated: there are no users yet at this point. The creator
    then joins their own group through the normal join route like everyone else.
    """
    group = Group(name=body.name, invite_code=_generate_invite_code(db))
    db.add(group)
    db.commit()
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
