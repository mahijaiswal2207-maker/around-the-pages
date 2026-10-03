"""Shared FastAPI dependencies: database session, "who is calling", and
"are they allowed to touch this group's data".

HOW IDENTITY WORKS
-------------------
Real accounts, real passwords - see app/routers/auth.py for the full flow
(register -> verify email -> log in). The short version, for what matters here:

  1. POST /auth/login checks email+password and, if the account is verified,
     issues a JWT and sets it as an httpOnly, Secure cookie (never returned in the
     JSON body - client-side JS never touches the token itself).
  2. The browser's cookie jar sends that cookie back automatically on every
     request to this API (see Settings.cookie_samesite/cookie_secure in
     config.py, which pick the SameSite/Secure pairing from ENVIRONMENT).
  3. get_current_user below reads the cookie, verifies the JWT's signature and
     expiry (app/security.py), and loads the User it names.

Every route that needs to know "who is this" depends on CurrentUser (or one of
the Member* dependencies below, which also check group membership) - never on
anything the client claims about itself in a request body or query param. That
was already true before this file read a header instead of a cookie; only the
mechanism of *how* identity is established changed, not the rule that every
other router in this app is written against.

Group data is still *scoped* on top of that: a caller can only read or write
data for groups they are actually a GroupMember of, checked fresh on every
request in ensure_member below - being logged in proves who you are, not which
clubs you're allowed to see.
"""

from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models import BookPick, Group, GroupMember, MemberProgress, Nomination, User
from app.security import ACCESS_TOKEN_COOKIE, InvalidToken, decode_access_token

DB = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DB,
    settings: Annotated[Settings, Depends(get_settings)],
    access_token: Annotated[str | None, Cookie()] = None,
) -> User:
    """Resolve the caller from the access-token cookie (see module docstring)."""
    if access_token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    try:
        user_id = decode_access_token(access_token, settings)
    except InvalidToken:
        # Covers "expired", "tampered with", and "signed with an old JWT_SECRET" -
        # the client's response is the same either way: sign in again.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your session has expired. Please sign in again.")
    user = db.get(User, user_id)
    if user is None:
        # The account this token named no longer exists. Same client-side handling
        # as an expired token - sign in again - so no need to distinguish it.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your session has expired. Please sign in again.")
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
