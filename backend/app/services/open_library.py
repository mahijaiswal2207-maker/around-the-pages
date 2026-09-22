"""Thin client for the Open Library search API (https://openlibrary.org/dev/docs/api/search).

Kept out of the router so the HTTP details (URL, field names, timeouts, mapping to
our own shape) are in one place and the router only deals with our schemas.
"""

import httpx

from app.config import get_settings
from app.schemas.book import BookCandidate

SEARCH_URL = "https://openlibrary.org/search.json"
TRENDING_URL = "https://openlibrary.org/trending/daily.json"
COVER_URL = "https://covers.openlibrary.org/b/id/{cover_id}-M.jpg"

# Open Library is a free, volunteer-run service and is sometimes slow (I saw ~3s
# typical and the occasional timeout while building this). A bounded timeout means a
# hung upstream becomes a clear error for the user instead of a hung request here.
_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


class OpenLibraryError(Exception):
    """Open Library was unreachable, too slow, or returned something unusable."""


def _fetch(url: str, params: dict) -> dict:
    """GET one Open Library endpoint and return its parsed JSON body.

    Shared by every function below (currently search and trending): same headers,
    same bounded timeout, same translation of "the network misbehaved" or "the body
    wasn't JSON" into a single OpenLibraryError. Callers only need to handle that one
    exception type, whichever Open Library endpoint they went through.
    """
    try:
        response = httpx.get(
            url,
            params=params,
            headers={"User-Agent": get_settings().open_library_user_agent},
            timeout=_TIMEOUT,
        )
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:  # ValueError = body wasn't JSON
        raise OpenLibraryError(str(exc) or exc.__class__.__name__) from exc


def _to_candidates(docs: list[dict]) -> list[BookCandidate]:
    return [c for doc in docs if (c := _to_candidate(doc)) is not None]


def search_by_title(title: str, limit: int = 10) -> list[BookCandidate]:
    data = _fetch(
        SEARCH_URL,
        {
            "title": title,
            "limit": limit,
            # Ask only for what we use; the default payload is much larger.
            "fields": "key,title,author_name,cover_i,number_of_pages_median",
        },
    )
    return _to_candidates(data.get("docs", []))


def trending(limit: int = 20) -> list[BookCandidate]:
    """Books currently popular on Open Library, for a default "browse" view before
    anyone has typed a search - see openlibrary.org/trending/daily.json.

    Same response shape as search (a list of work-like dicts, just under "works"
    instead of "docs"), and _to_candidate's field names line up with both, so no
    separate mapping was needed. One field it never has: number_of_pages_median (the
    endpoint doesn't return it), which just means BookCandidate.total_pages comes back
    None for every trending result - already handled by the nominate UI the same way
    a page-count-less search result is.
    """
    data = _fetch(TRENDING_URL, {"limit": limit, "fields": "key,title,author_name,cover_i"})
    return _to_candidates(data.get("works", []))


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
