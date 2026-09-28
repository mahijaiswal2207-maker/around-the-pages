"""Book records and Open Library search.

Books are shared catalogue data (not owned by a group), so these routes only need
a valid user, not group membership. Requiring *some* valid user also keeps the
search route from being a free public proxy to Open Library on our behalf.
"""

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.deps import DB, get_current_user
from app.models import Book
from app.schemas.book import BookCandidate, BookCreate, BookOut, BookUpdate
from app.services import open_library

router = APIRouter(prefix="/books", tags=["books"], dependencies=[Depends(get_current_user)])


def _open_library_call(call: Callable[[], list[BookCandidate]], *, when: str) -> list[BookCandidate]:
    """Run an Open Library service call, turning a failure into one consistent 502.

    Shared by /search and /trending below: both go through the same timeout/error
    handling in app/services/open_library.py (search_by_title and trending both funnel
    through _fetch there), and this is the matching shared piece on the router side, so
    there's exactly one place - not two copies drifting apart - that decides how an
    Open Library failure looks to the frontend.
    """
    try:
        return call()
    except open_library.OpenLibraryError as exc:
        # 502: *we* are fine, the upstream we depend on isn't.
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"Open Library {when} is unavailable right now ({exc}). Try again in a moment.",
        ) from exc


# Declared before "/{book_id}" so "search"/"trending" are never parsed as a book id.
@router.get("/search", response_model=list[BookCandidate])
def search_books(q: str = Query(min_length=2, max_length=200)) -> list[BookCandidate]:
    """Search Open Library by title and return candidates the user can pick from.

    Nothing is saved here. The chosen candidate is POSTed to /books, which creates
    the real record; that keeps searching side-effect free.
    """
    return _open_library_call(lambda: open_library.search_by_title(q.strip()), when="search")


@router.get("/trending", response_model=list[BookCandidate])
def trending_books(
    limit: int = Query(default=open_library.TRENDING_DEFAULT_LIMIT, ge=1, le=open_library.TRENDING_CANDIDATES),
) -> list[BookCandidate]:
    """Books currently popular on Open Library - a default, non-empty view for the
    "Vote for Next" page before anyone has typed a search. Same response shape as
    /search (BookCandidate), except that here total_pages is always populated:
    open_library.trending() looks each one up and drops any without a page count,
    so nominating one never needs a manual page entry. The list is cached for an
    hour, so most requests never touch Open Library at all.
    """
    return _open_library_call(lambda: open_library.trending(limit=limit), when="trending books")


@router.post("", response_model=BookOut, status_code=status.HTTP_201_CREATED)
def create_book(body: BookCreate, response: Response, db: DB) -> Book:
    """Create a book, or return the existing one if this Open Library work is already stored.

    Idempotent on open_library_id so two members nominating the same book share one row.
    """
    if body.open_library_id:
        existing = _get_by_open_library_id(db, body.open_library_id)
        if existing is not None:
            return _reuse(existing, body, db, response)

    book = Book(**body.model_dump())
    db.add(book)
    try:
        db.commit()
    except IntegrityError:
        # Lost a race with a concurrent request creating the same open_library_id.
        db.rollback()
        # Only a duplicate open_library_id is recoverable. Without the guard, a None id
        # would query "IS NULL" and hand back some unrelated manually-entered book.
        existing = _get_by_open_library_id(db, body.open_library_id) if body.open_library_id else None
        if existing is None:
            raise
        return _reuse(existing, body, db, response)
    return book


def _get_by_open_library_id(db, open_library_id: str) -> Book | None:
    return db.scalar(select(Book).where(Book.open_library_id == open_library_id))


def _reuse(existing: Book, body: BookCreate, db, response: Response) -> Book:
    # Open Library often lacks a page count, and the nominate UI asks the user to
    # supply one. Accept it if we don't have one yet, but never overwrite a stored
    # value: any member could otherwise silently change a book everyone shares.
    if existing.total_pages is None and body.total_pages is not None:
        existing.total_pages = body.total_pages
        db.commit()
    response.status_code = status.HTTP_200_OK  # found, not created
    return existing


@router.get("/{book_id}", response_model=BookOut)
def get_book(book_id: int, db: DB) -> Book:
    book = db.get(Book, book_id)
    if book is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Book not found")
    return book


@router.patch("/{book_id}", response_model=BookOut)
def update_book(book_id: int, body: BookUpdate, db: DB) -> Book:
    """Fill in a page count a nomination was made without.

    Only works while total_pages is still unset - like _reuse() above, this never
    overwrites a value that's already there, since a book is shared: several picks
    (past, current, or nominated) could be pointing at this same row, and letting
    any member silently change an established page count out from under them would
    be a bigger, riskier edit than "fill in the blank" is meant to allow.
    """
    book = db.get(Book, book_id)
    if book is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Book not found")
    if book.total_pages is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This book's page count is already set")
    book.total_pages = body.total_pages
    db.commit()
    return book
