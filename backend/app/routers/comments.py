"""Discussion comments, with spoiler gating."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.deps import DB, CurrentUser, MemberPick, ensure_member, member_page
from app.models import BookPick, Comment, User
from app.schemas.comment import CommentCreate, CommentOut
from app.schemas.common import UserOut

pick_router = APIRouter(prefix="/picks/{pick_id}/comments", tags=["comments"])
router = APIRouter(prefix="/comments", tags=["comments"])


# ---------------------------------------------------------------------------
# SPOILER GATING
#
# A comment marked as a spoiler is written by someone who is on page N. It is
# safe for a reader only once they've reached that same point in the book.
#
#   gated  <=>  spoiler_flag
#               AND the viewer is not the author
#               AND viewer's current page  <  author's page when they posted
#
# Decisions worth knowing:
#  * We compare against the author's page *at time of posting* (a snapshot stored on
#    the comment), not their page today. Otherwise a spoiler posted at page 50 would
#    become "more spoilery" as the author reads on, and would re-hide itself from
#    people who had already read past it.
#  * Non-spoiler comments are never gated, whatever the pages are.
#  * A viewer with no progress row counts as page 0, so a brand-new member is gated
#    from every spoiler. That is the safe default.
#  * The server withholds the text of a gated comment (content = null) instead of
#    sending it and trusting the UI to blur it. The comment still appears in the
#    list, flagged is_gated, so the UI can show a "reveal anyway" control; revealing
#    is an explicit second request (GET /comments/{id}).
# ---------------------------------------------------------------------------
def is_gated(comment: Comment, viewer_id: int, viewer_page: int) -> bool:
    return (
        comment.spoiler_flag
        and comment.user_id != viewer_id
        and viewer_page < comment.author_page_at_post
    )


def _to_out(comment: Comment, *, gated: bool) -> CommentOut:
    return CommentOut(
        id=comment.id,
        pick_id=comment.pick_id,
        user=UserOut.model_validate(comment.user),
        content=None if gated else comment.content,
        created_at=comment.created_at,
        spoiler_flag=comment.spoiler_flag,
        author_page_at_post=comment.author_page_at_post,
        is_gated=gated,
    )


@pick_router.post("", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def post_comment(pick: MemberPick, body: CommentCreate, user: CurrentUser, db: DB) -> CommentOut:
    comment = Comment(
        pick_id=pick.id,
        user_id=user.id,
        content=body.content,
        spoiler_flag=body.spoiler_flag,
        # Snapshot the author's page now; see the gating notes above.
        author_page_at_post=member_page(db, pick.id, user.id),
    )
    db.add(comment)
    db.commit()
    comment.user = user  # already loaded; avoids a refetch when building the response
    # An author always sees their own comment, so this is never gated.
    return _to_out(comment, gated=False)


@pick_router.get("", response_model=list[CommentOut])
def list_comments(pick: MemberPick, user: CurrentUser, db: DB) -> list[CommentOut]:
    """The pick's thread, oldest first, with spoilers gated for this viewer."""
    viewer_page = member_page(db, pick.id, user.id)
    comments = db.scalars(
        select(Comment)
        .where(Comment.pick_id == pick.id)
        .options(joinedload(Comment.user))
        .order_by(Comment.created_at, Comment.id)
    )
    return [_to_out(c, gated=is_gated(c, user.id, viewer_page)) for c in comments]


@router.get("/{comment_id}", response_model=CommentOut)
def reveal_comment(comment_id: int, user: CurrentUser, db: DB) -> CommentOut:
    """Return one comment's full text, even if the list gated it: "reveal anyway".

    The reader is choosing to see a spoiler, which is their call, so this doesn't
    re-apply the gate. It still requires membership in the comment's group.
    """
    comment = db.scalar(
        select(Comment).where(Comment.id == comment_id).options(joinedload(Comment.user))
    )
    if comment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Comment not found")
    pick = db.get(BookPick, comment.pick_id)
    ensure_member(db, pick.group_id, user)
    return _to_out(comment, gated=False)


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(comment_id: int, user: CurrentUser, db: DB) -> None:
    """Delete a comment. Only the member who posted it may delete it - same
    ownership pattern as DELETE /highlights/{id} in routers/highlights.py:
    membership is checked before ownership, so a non-member gets the same 403 an
    outsider poking at someone else's comment would, rather than a 404 that would
    leak whether the id exists.
    """
    comment = db.get(Comment, comment_id)
    if comment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Comment not found")

    pick = db.get(BookPick, comment.pick_id)
    ensure_member(db, pick.group_id, user)

    if comment.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only delete your own comments")

    db.delete(comment)
    db.commit()
