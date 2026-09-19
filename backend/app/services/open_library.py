"""Thin client for the Open Library search API (https://openlibrary.org/dev/docs/api/search).

Kept out of the router so the HTTP details (URL, field names, timeouts, mapping to
our own shape) are in one place and the router only deals with our schemas.
"""

import httpx

from app.config import get_settings
from app.schemas.book import BookCandidate

SEARCH_URL = "https://openlibrary.org/search.json"
COVER_URL = "https://covers.openlibrary.org/b/id/{cover_id}-M.jpg"

# Open Library is a free, volunteer-run service and is sometimes slow (I saw ~3s
# typical and the occasional timeout while building this). A bounded timeout means a
# hung upstream becomes a clear error for the user instead of a hung request here.
_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


class OpenLibraryError(Exception):
    """Open Library was unreachable, too slow, or returned something unusable."""


def search_by_title(title: str, limit: int = 10) -> list[BookCandidate]:
    try:
        response = httpx.get(
            SEARCH_URL,
            params={
                "title": title,
                "limit": limit,
                # Ask only for what we use; the default payload is much larger.
                "fields": "key,title,author_name,cover_i,number_of_pages_median",
            },
            headers={"User-Agent": get_settings().open_library_user_agent},
            timeout=_TIMEOUT,
        )
        response.raise_for_status()
        docs = response.json().get("docs", [])
    except (httpx.HTTPError, ValueError) as exc:  # ValueError = body wasn't JSON
        raise OpenLibraryError(str(exc) or exc.__class__.__name__) from exc

    return [c for doc in docs if (c := _to_candidate(doc)) is not None]


def _to_candidate(doc: dict) -> BookCandidate | None:
    key = doc.get("key")  # e.g. "/works/OL27482W"
    title = doc.get("title")
    if not key or not title:
        return None  # nothing usable to nominate

    authors = doc.get("author_name") or []
    cover_id = doc.get("cover_i")
    pages = doc.get("number_of_pages_median")
    return BookCandidate(
        open_library_id=key.rsplit("/", 1)[-1],
        title=title,
        # Anthologies list dozens of authors; two is plenty for a search-result card.
        author=", ".join(authors[:2]) or "Unknown author",
        cover_url=COVER_URL.format(cover_id=cover_id) if cover_id else None,
        total_pages=pages if isinstance(pages, int) and pages > 0 else None,
    )
