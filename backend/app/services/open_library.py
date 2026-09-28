"""Thin client for the Open Library search API (https://openlibrary.org/dev/docs/api/search).

Kept out of the router so the HTTP details (URL, field names, timeouts, mapping to
our own shape) are in one place and the router only deals with our schemas.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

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

# Trending needs one extra lookup per book (see trending() below), so a slow one
# must not hold up the whole list: a much shorter per-request timeout than the
# search route's, with the trade-off that a lookup which times out simply drops
# that book from this response (and stops it being cached) rather than failing it.
_LOOKUP_TIMEOUT = httpx.Timeout(6.0, connect=3.0)

# How many page-count lookups run at once. Measured against the live API while
# building this: 5 workers finished 30 lookups in ~7s, 10 workers took ~10s - Open
# Library slows down under more parallelism, so more is not faster. 5 it is.
_LOOKUP_CONCURRENCY = 5

# Candidates fetched from the trending endpoint, before dropping the ones with no
# page count, and how many of the survivors a request gets back by default.
TRENDING_CANDIDATES = 30
TRENDING_DEFAULT_LIMIT = 15

_TRENDING_TTL_SECONDS = 60 * 60


class OpenLibraryError(Exception):
    """Open Library was unreachable, too slow, or returned something unusable."""


def _fetch(url: str, params: dict, timeout: httpx.Timeout = _TIMEOUT) -> dict:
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
            timeout=timeout,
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


def _page_count(work_id: str) -> int | None:
    """One work's page count, by the same field the search route reads
    (number_of_pages_median), asked for by work key: search.json?q=key:/works/OL...W.
    None if Open Library has the work but no page count for it. Raises
    OpenLibraryError if the lookup itself failed - which is not the same thing, see
    trending()."""
    data = _fetch(
        SEARCH_URL,
        {"q": f"key:/works/{work_id}", "fields": "key,number_of_pages_median", "limit": 1},
        timeout=_LOOKUP_TIMEOUT,
    )
    docs = data.get("docs") or []
    pages = docs[0].get("number_of_pages_median") if docs else None
    return pages if isinstance(pages, int) and pages > 0 else None


# (expires_at, books). One entry, not a dict: there is only one trending list.
_trending_cache: tuple[float, list[BookCandidate]] | None = None
# Held while the list is being rebuilt, so N people opening the Vote page at once
# with a cold cache trigger one round of 30 lookups between them, not N.
_trending_lock = threading.Lock()


def _now() -> float:
    return time.monotonic()  # its own function so tests can move the clock


def clear_trending_cache() -> None:
    global _trending_cache
    _trending_cache = None


def _cached_trending() -> list[BookCandidate] | None:
    if _trending_cache is not None and _now() < _trending_cache[0]:
        return _trending_cache[1]
    return None


def trending(limit: int = TRENDING_DEFAULT_LIMIT) -> list[BookCandidate]:
    """Books currently popular on Open Library, every one with a page count - the
    Vote page's default view, where nominating should never need a manual page entry.

    openlibrary.org/trending/daily.json returns no page counts at all (confirmed
    against the live endpoint: no page-ish field on a work, nor on its nested
    editions), so each candidate costs one more request: the same
    number_of_pages_median the search route reads, looked up by work key. Those
    run in parallel (_LOOKUP_CONCURRENCY at a time, each with a short timeout). Any
    book still without a page count is dropped, so TRENDING_CANDIDATES are fetched
    up front to leave a useful number after filtering.

    The finished list is cached in memory for an hour. `limit` only trims the
    cached list - it is not part of the cache key, so asking for 5 and then 15
    costs one rebuild, not two.

    Two different ways a book can be missing, handled differently on purpose:
      * Open Library answered and has no page count -> dropped, and that's a
        stable fact, so it's fine to cache.
      * The lookup itself failed (timeout, 5xx) -> dropped from this response too,
        but NOT cached: an hour of a list missing a book only because of one slow
        request would be the wrong thing to remember. If every lookup failed, that's
        an OpenLibraryError (a 502 upstream), not an empty list dressed up as a result.
    """
    global _trending_cache
    cached = _cached_trending()
    if cached is not None:
        return cached[:limit]

    with _trending_lock:
        cached = _cached_trending()  # someone else may have rebuilt it while we waited
        if cached is not None:
            return cached[:limit]

        data = _fetch(TRENDING_URL, {"limit": TRENDING_CANDIDATES, "fields": "key,title,author_name,cover_i"})
        candidates = _to_candidates(data.get("works", []))

        def look_up(book: BookCandidate) -> tuple[int | None, bool]:
            try:
                return _page_count(book.open_library_id), False
            except OpenLibraryError:
                return None, True

        with ThreadPoolExecutor(max_workers=_LOOKUP_CONCURRENCY) as pool:
            outcomes = list(pool.map(look_up, candidates))  # map keeps trending's own order

        failed = sum(1 for _, errored in outcomes if errored)
        if candidates and failed == len(candidates):
            raise OpenLibraryError("page count lookups all failed")

        books = [
            book.model_copy(update={"total_pages": pages})
            for book, (pages, _) in zip(candidates, outcomes)
            if pages is not None
        ]
        if failed == 0:
            _trending_cache = (_now() + _TRENDING_TTL_SECONDS, books)
        return books[:limit]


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
