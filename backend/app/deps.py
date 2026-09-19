"""Shared FastAPI dependencies: database session, "who is calling", and
"are they allowed to touch this group's data".

WHY THERE IS NO REAL AUTHENTICATION
-----------------------------------
This app is for a small group of friends, so it uses a deliberately lightweight
"join flow" instead of accounts and passwords:

  1. Someone shares the group's invite code.
  2. A friend enters the code plus a display name (POST /groups/{code}/join).
  3. The server creates a User, adds them to the group, and returns user_id.
  4. The browser keeps user_id in localStorage and sends it on every request in
     the `X-User-Id` header.

The invite code acts as the shared secret for *getting in*; after that, the
user_id is simply an identity claim. Consequences worth knowing:

  * Anyone who learns another member's numeric user_id can act as them. That is
    an accepted trade-off for a private club with no sensitive data, and it is
    the thing to replace (with sessions/JWTs/OAuth) if the app ever needs to be
    safe against untrusted users.
  * Everything below is still *scoped*: a caller can only read or write data for
    groups they are a member of, so knowing one group's invite code never exposes
    another group's data.

Every route that touches group data goes through these dependencies, so the
"is this person in this group?" rule lives in exactly one place.
"""

from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import BookPick, Group, GroupMember, MemberProgress, Nomination, User

DB = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DB,
    x_user_id: Annotated[int | None, Header()] = None,
) -> User:
    """Resolve the caller from the X-User-Id header (see module docstring)."""
    if x_user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing X-User-Id header")
    user = db.get(User, x_user_id)
    if user is None:
        # The client should treat this as "your saved identity is stale: re-join".
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def ensure_member(db: Session, group_id: int, user: User) -> None:
    if db.get(GroupMember, (group_id, user.id)) is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not a member of this group")


def get_group_as_member(group_id: int, user: CurrentUser, db: DB) -> Group:
    group = db.get(Group, group_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group not found")
    ensure_member(db, group.id, user)
    return group


def get_pick_as_member(pick_id: int, user: CurrentUser, db: DB) -> BookPick:
    pick = db.get(BookPick, pick_id)
    if pick is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pick not found")
    ensure_member(db, pick.group_id, user)
    return pick


def get_nomination_as_member(nomination_id: int, user: CurrentUser, db: DB) -> Nomination:
    nomination = db.get(Nomination, nomination_id)
    if nomination is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nomination not found")
    ensure_member(db, nomination.group_id, user)
    return nomination


MemberGroup = Annotated[Group, Depends(get_group_as_member)]
MemberPick = Annotated[BookPick, Depends(get_pick_as_member)]
MemberNomination = Annotated[Nomination, Depends(get_nomination_as_member)]


def member_page(db: Session, pick_id: int, user_id: int) -> int:
    """A member's current page on a pick; 0 if they haven't reported any progress."""
    page = db.scalar(
        select(MemberProgress.current_page).where(
            MemberProgress.pick_id == pick_id, MemberProgress.user_id == user_id
        )
    )
    return page or 0
