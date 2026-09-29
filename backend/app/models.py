"""SQLAlchemy ORM models (the database shape).

These are deliberately separate from the Pydantic schemas in app/schemas/, which
describe the API shape. Keeping the two apart means we can change what the API
exposes (e.g. redacting a spoiler comment's text) without touching the tables.
"""

import enum
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class PickStatus(enum.StrEnum):
    CURRENT = "current"
    PAST = "past"
    NOMINATED = "nominated"


class User(Base):
    """A real account: email + password, not just a display name (see
    app/routers/auth.py). `name` is still just a display name - it's what shows up
    on progress cards, comments, highlights - but it no longer *is* someone's
    identity the way it did before this table had an email/password at all.
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(80))
    # Nothing sets this yet; the frontend falls back to initials.
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    # Gates login (see routers/auth.py's login route) - an unverified account can't
    # sign in yet, only ask for the verification email to be resent.
    email_verified: Mapped[bool] = mapped_column(default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Self-service password recovery that doesn't depend on email (see
    # routers/auth.py's /auth/forgot-password/lookup and /reset) - independent of
    # EMAIL_FEATURES_ENABLED and the EmailVerificationToken/PasswordResetToken
    # machinery below. Both nullable: every *new* registration is required to set
    # them (schemas/auth.py's RegisterIn), but an account created before this round
    # has neither, and there's no email or password to derive a sensible value from
    # to backfill - see migration 0006. A null security_question is exactly what
    # routers/auth.py's lookup route uses to tell such an account apart and point
    # its owner at the admin script (scripts/reset_password.py) instead.
    security_question: Mapped[str | None] = mapped_column(String(200))
    # Hashed the same way as hashed_password (passlib/bcrypt via
    # app/security.py's hash_password) - never store an answer in plain text,
    # it's still a shared secret even though it's lower-entropy than a password.
    security_answer_hash: Mapped[str | None] = mapped_column(String(255))


class EmailVerificationToken(Base):
    """A one-time link's token, minted by POST /auth/register or
    /auth/resend-verification and consumed by POST /auth/verify-email."""

    __tablename__ = "email_verification_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PasswordResetToken(Base):
    """Same shape as EmailVerificationToken, kept as its own table (rather than one
    shared "tokens" table with a `purpose` column) so each kind's lifetime and the
    route that consumes it stay simple to read and to query - one WHERE clause
    each, no "and purpose = ..." on every lookup."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    invite_code: Mapped[str] = mapped_column(String(16), unique=True, index=True)

    members: Mapped[list["GroupMember"]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )

    __table_args__ = (
        # Case-insensitive: a functional index on lower(name), not a plain UNIQUE on
        # name, so "Page Turners" and "page turners" collide. The route checks this
        # first and returns a friendly 409; this index is the race-proof backstop for
        # two people submitting the same name at once (see routers/groups.py).
        Index("uq_groups_name_lower", text("lower(name)"), unique=True),
    )


class GroupMember(Base):
    __tablename__ = "group_members"

    # Composite primary key: a user can be in a group at most once.
    group_id: Mapped[int] = mapped_column(
        ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    group: Mapped[Group] = relationship(back_populates="members")
    user: Mapped[User] = relationship()


class Book(Base):
    """A book record, shared across groups (it is catalogue data, not club data)."""

    __tablename__ = "books"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(500))
    author: Mapped[str] = mapped_column(String(500))
    cover_url: Mapped[str | None] = mapped_column(String(500))
    # Nullable because Open Library frequently has no page count. The UI asks
    # the user to type one in before nominating in that case.
    total_pages: Mapped[int | None] = mapped_column(Integer)
    # Unique so the same Open Library work is only stored once. Manually
    # entered books leave this NULL (Postgres allows many NULLs under UNIQUE).
    open_library_id: Mapped[str | None] = mapped_column(String(64), unique=True)

    __table_args__ = (
        CheckConstraint("total_pages IS NULL OR total_pages > 0", name="ck_books_pages_positive"),
    )


class BookPick(Base):
    """A book a group is reading / has read. `status` says where it is in that life.

    A group can have any number of picks with status CURRENT at once - there is
    deliberately no "one current pick per group" constraint here (there used to be
    one, a partial unique index; it's gone as of this table's current shape).
    Each pick, and each member's progress against it, is independent: see
    MemberProgress.finished and routers/progress.py's completion check, which is
    scoped to a single pick_id and never assumes a group has only one going.
    """

    __tablename__ = "book_picks"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"))
    status: Mapped[PickStatus] = mapped_column(
        # values_callable stores "current"/"past"/"nominated" rather than the
        # member names, so the DB values match the API values.
        Enum(PickStatus, name="pick_status", values_callable=lambda e: [m.value for m in e])
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    book: Mapped[Book] = relationship(lazy="joined")


class MemberProgress(Base):
    __tablename__ = "member_progress"

    id: Mapped[int] = mapped_column(primary_key=True)
    pick_id: Mapped[int] = mapped_column(ForeignKey("book_picks.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    current_page: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    rating: Mapped[int | None] = mapped_column(Integer)
    thoughts_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    # A member's own "I finished reading this" flag, independent of every other
    # member's. A pick moves group-wide from current to past once every current
    # GroupMember has finished=true on their row for *that* pick - see
    # routers/progress.py's completion check. Setting current_page to the book's
    # total_pages is not treated as "finished" on its own: the page count can be
    # unknown, approximate, or just never updated, so this is an explicit signal.
    finished: Mapped[bool] = mapped_column(default=False, server_default="false")
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        # One row per (pick, member): this is what makes "upsert" well-defined.
        UniqueConstraint("pick_id", "user_id", name="uq_member_progress_pick_user"),
        CheckConstraint("current_page >= 0", name="ck_member_progress_page_nonneg"),
        CheckConstraint("rating IS NULL OR rating BETWEEN 1 AND 5", name="ck_member_progress_rating"),
    )


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    pick_id: Mapped[int] = mapped_column(ForeignKey("book_picks.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    spoiler_flag: Mapped[bool] = mapped_column(default=False, server_default="false")
    # NOT in the original spec, but required by it: spoiler gating compares the
    # viewer's page against "the comment author's page at time of posting".
    # MemberProgress only stores the author's *current* page, which keeps moving,
    # so we snapshot it here when the comment is written.
    author_page_at_post: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    user: Mapped[User] = relationship()

    __table_args__ = (Index("ix_comments_pick_id_created_at", "pick_id", "created_at"),)


class Nomination(Base):
    __tablename__ = "nominations"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"))
    nominated_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))

    book: Mapped[Book] = relationship(lazy="joined")
    nominator: Mapped[User] = relationship()
    votes: Mapped[list["Vote"]] = relationship(cascade="all, delete-orphan")

    __table_args__ = (
        # The same book can't be on a group's ballot twice.
        UniqueConstraint("group_id", "book_id", name="uq_nominations_group_book"),
    )


class Vote(Base):
    __tablename__ = "votes"

    # Composite primary key = "one vote per user per nomination", enforced by the DB.
    nomination_id: Mapped[int] = mapped_column(
        ForeignKey("nominations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


class Highlight(Base):
    """A photo a member uploaded of a quote/passage, tied to one pick.

    image_url points at Cloudinary (the file itself never passes through this
    backend - see app/routers/uploads.py for the signed direct-upload flow).
    """

    __tablename__ = "highlights"

    id: Mapped[int] = mapped_column(primary_key=True)
    # No index=True here: the composite index below already covers plain
    # "WHERE pick_id = ?" lookups as a leftmost prefix, so a separate
    # single-column index would just be dead weight (same reasoning as
    # Comment, just below).
    pick_id: Mapped[int] = mapped_column(ForeignKey("book_picks.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    image_url: Mapped[str] = mapped_column(String(1000))
    caption: Mapped[str | None] = mapped_column(String(2000))
    page_number: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship()

    __table_args__ = (
        CheckConstraint("page_number IS NULL OR page_number > 0", name="ck_highlights_page_positive"),
        Index("ix_highlights_pick_id_created_at", "pick_id", "created_at"),
    )
