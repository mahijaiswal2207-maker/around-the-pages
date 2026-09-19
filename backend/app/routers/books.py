"""Book records and Open Library search.

Books are shared catalogue data (not owned by a group), so these routes only need
a valid user, not group membership. Requiring *some* valid user also keeps the
search route from being a free public proxy to Open Library on our behalf.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.deps import DB, get_current_user
from app.models import Book
from app.schemas.book import BookCandidate, BookCreate, BookOut
from app.services import open_library

router = APIRouter(prefix="/books", tags=["books"], dependencies=[Depends(get_current_user)])


# Declared before "/{book_id}" so "search" is never parsed as a book id.
@router.get("/search", response_model=list[BookCandidate])
def search_books(q: str = Query(min_length=2, max_length=200)) -> list[BookCandidate]:
    """Search Open Library by title and return candidates the user can pick from.

    Nothing is saved here. The chosen candidate is POSTed to /books, which creates
    the real record; that keeps searching side-effect free.
    """
    try:
        return open_library.search_by_title(q.strip())
    except open_library.OpenLibraryError as exc:
        # 502: *we* are fine, the upstream we depend on isn't.
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"Open Library search is unavailable right now ({exc}). Try again in a moment.",
        ) from exc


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
