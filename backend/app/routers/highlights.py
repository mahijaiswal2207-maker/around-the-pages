"""Highlights: a gallery of members' photos of quotes/passages for a pick."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.config import Settings, get_settings
from app.deps import DB, CurrentUser, MemberPick, ensure_member
from app.models import BookPick, Highlight
from app.schemas.highlight import HighlightCreate, HighlightOut
from app.services import cloudinary

# Same split as comments.py / picks.py: collection routes hang off the pick
# they belong to, the single-item delete is addressed directly by its own id.
pick_router = APIRouter(prefix="/picks/{pick_id}/highlights", tags=["highlights"])
router = APIRouter(prefix="/highlights", tags=["highlights"])


@pick_router.post("", response_model=HighlightOut, status_code=status.HTTP_201_CREATED)
def create_highlight(
    pick: MemberPick,
    body: HighlightCreate,
    user: CurrentUser,
    db: DB,
    settings: Settings = Depends(get_settings),
) -> Highlight:
    """Save a highlight after the browser has already uploaded the photo straight
    to Cloudinary (see app/routers/uploads.py) - this route never sees file bytes,
    only the resulting URL.

    The uploader is always the caller (`user`, from X-User-Id), never a client-
    supplied field: the same rule every other write in this app follows, so no
    one can post a highlight "as" someone else by editing the request body.
    """
    if not cloudinary.is_url_from_our_cloud(body.image_url, settings):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "That doesn't look like an image uploaded through this app.",
        )

    highlight = Highlight(
        pick_id=pick.id,
        user_id=user.id,
        image_url=body.image_url,
        caption=body.caption,
        page_number=body.page_number,
    )
    db.add(highlight)
    db.commit()
    highlight.user = user  # already loaded; avoids a refetch for the response
    return highlight


@pick_router.get("", response_model=list[HighlightOut])
def list_highlights(pick: MemberPick, db: DB) -> list[Highlight]:
    """A pick's highlights, most recent first."""
    return list(
        db.scalars(
            select(Highlight)
            .where(Highlight.pick_id == pick.id)
            .options(joinedload(Highlight.user))
            .order_by(Highlight.created_at.desc(), Highlight.id.desc())
        )
    )


@router.delete("/{highlight_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_highlight(highlight_id: int, user: CurrentUser, db: DB) -> None:
    """Delete a highlight. Only the member who posted it may delete it.

    This only removes the database row (and the pick/group-membership check
    below still applies) - the underlying Cloudinary asset is left in place.
    Cloudinary deletion needs a signed admin-API call of its own; skipped here
    to keep this route symmetric with the rest of the app's soft footprint
    (nothing else in this codebase calls out to delete an uploaded asset either),
    and because an orphaned image in our own Cloudinary account costs nothing
    and exposes nothing further once its Highlight row is gone.
    """
    highlight = db.get(Highlight, highlight_id)
    if highlight is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Highlight not found")

    pick = db.get(BookPick, highlight.pick_id)
    ensure_member(db, pick.group_id, user)

    if highlight.user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only delete your own highlights")

    db.delete(highlight)
    db.commit()
