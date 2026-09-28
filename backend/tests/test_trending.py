"""open_library.trending(): every book comes back with a page count, and the
finished list is cached. No network - `_fetch`, the one function both Open Library
endpoints go through, is replaced with a fake that answers the two kinds of request
trending() makes (the trending list itself, then one page-count lookup per book).
"""

import threading
import time
from unittest.mock import patch

import pytest

from app.services import open_library
from app.services.open_library import OpenLibraryError


def _works(n: int) -> list[dict]:
    return [
        {"key": f"/works/OL{i}W", "title": f"Book {i}", "author_name": [f"Author {i}"], "cover_i": i}
        for i in range(1, n + 1)
    ]


class FakeOpenLibrary:
    """`pages` maps work id -> page count (None = Open Library knows the work but has
    no count; an Exception value = that lookup fails). Records every call."""

    def __init__(self, n=30, pages=None, trending_error=None):
        self.n = n
        self.pages = pages if pages is not None else {f"OL{i}W": 100 + i for i in range(1, n + 1)}
        self.trending_error = trending_error
        self.trending_calls: list[dict] = []
        self.lookup_calls: list[tuple[str, object]] = []
        self._active = 0
        self.max_active = 0
        self._lock = threading.Lock()
        self.lookup_delay = 0.0

    def __call__(self, url, params, timeout=None):
        if url == open_library.TRENDING_URL:
            self.trending_calls.append(params)
            if self.trending_error:
                raise self.trending_error
            return {"works": _works(self.n)}

        assert url == open_library.SEARCH_URL, url
        work_id = params["q"].removeprefix("key:/works/")
        with self._lock:
            self._active += 1
            self.max_active = max(self.max_active, self._active)
            self.lookup_calls.append((work_id, timeout))
        try:
            if self.lookup_delay:
                time.sleep(self.lookup_delay)
            outcome = self.pages.get(work_id)
            if isinstance(outcome, Exception):
                raise outcome
            if outcome is None:
                return {"docs": [{"key": f"/works/{work_id}"}]}  # work found, no number_of_pages_median
            return {"docs": [{"key": f"/works/{work_id}", "number_of_pages_median": outcome}]}
        finally:
            with self._lock:
                self._active -= 1


def _run(fake, **kwargs):
    with patch.object(open_library, "_fetch", fake):
        return open_library.trending(**kwargs)


# --- page counts ----------------------------------------------------------------


def test_every_returned_book_has_a_page_count_in_trending_order():
    books = _run(FakeOpenLibrary(n=20), limit=20)
    assert [b.title for b in books] == [f"Book {i}" for i in range(1, 21)]
    assert [b.total_pages for b in books] == [100 + i for i in range(1, 21)]
    assert all(isinstance(b.total_pages, int) and b.total_pages > 0 for b in books)


def test_books_without_a_page_count_are_dropped():
    fake = FakeOpenLibrary(n=6, pages={"OL1W": 300, "OL2W": None, "OL3W": 0, "OL4W": 250, "OL5W": None, "OL6W": 410})
    books = _run(fake, limit=15)
    # None (no median), and 0 (not a real page count), both gone; order preserved.
    assert [b.title for b in books] == ["Book 1", "Book 4", "Book 6"]


def test_fetches_thirty_candidates_up_front_and_looks_up_each():
    fake = FakeOpenLibrary(n=30)
    _run(fake)
    assert fake.trending_calls[0]["limit"] == open_library.TRENDING_CANDIDATES == 30
    assert sorted(w for w, _ in fake.lookup_calls) == sorted(f"OL{i}W" for i in range(1, 31))


def test_limit_trims_the_survivors_and_defaults_to_fifteen():
    fake = FakeOpenLibrary(n=30)
    assert len(_run(fake)) == 15
    assert len(_run(fake, limit=5)) == 5


def test_lookups_use_the_short_timeout_not_the_default_one():
    fake = FakeOpenLibrary(n=3)
    _run(fake)
    assert len(fake.lookup_calls) == 3
    assert all(t == open_library._LOOKUP_TIMEOUT for _, t in fake.lookup_calls)
    assert open_library._LOOKUP_TIMEOUT.read < open_library._TIMEOUT.read


def test_lookups_run_in_parallel_but_never_more_than_the_limit():
    fake = FakeOpenLibrary(n=20)
    fake.lookup_delay = 0.05
    _run(fake)
    assert fake.max_active > 1  # genuinely concurrent, not one after another
    # A literal 5, not the constant: comparing the constant to itself would pass
    # for any value (found by mutation-testing this - raising it to 50 wasn't caught).
    assert fake.max_active <= 5


# --- failures ------------------------------------------------------------------


def test_a_failed_lookup_drops_that_book_without_failing_the_list():
    fake = FakeOpenLibrary(n=4)
    fake.pages["OL2W"] = OpenLibraryError("timeout")
    books = _run(fake)
    assert [b.title for b in books] == ["Book 1", "Book 3", "Book 4"]


def test_a_list_missing_books_because_of_failed_lookups_is_not_cached():
    fake = FakeOpenLibrary(n=4)
    fake.pages["OL2W"] = OpenLibraryError("timeout")
    assert len(_run(fake)) == 3

    fake.pages["OL2W"] = 222  # upstream recovers
    books = _run(fake)
    assert len(books) == 4  # retried, rather than remembering the gap for an hour
    assert len(fake.trending_calls) == 2


def test_every_lookup_failing_is_an_error_not_an_empty_list():
    fake = FakeOpenLibrary(n=5, pages={f"OL{i}W": OpenLibraryError("down") for i in range(1, 6)})
    with pytest.raises(OpenLibraryError):
        _run(fake)


def test_a_failed_trending_fetch_is_an_error_and_caches_nothing():
    with pytest.raises(OpenLibraryError):
        _run(FakeOpenLibrary(trending_error=OpenLibraryError("timeout")))
    fake = FakeOpenLibrary(n=3)
    assert len(_run(fake)) == 3  # the failure above didn't poison the cache
    assert len(fake.trending_calls) == 1


def test_books_legitimately_without_pages_do_not_prevent_caching():
    # "Open Library answered: no page count" is a stable fact (unlike a timeout),
    # so a list trimmed only by that is still worth remembering.
    fake = FakeOpenLibrary(n=4, pages={"OL1W": 100, "OL2W": None, "OL3W": 300, "OL4W": None})
    _run(fake)
    _run(fake)
    assert len(fake.trending_calls) == 1


# --- caching -------------------------------------------------------------------


def test_second_call_is_served_from_cache_with_no_upstream_requests():
    fake = FakeOpenLibrary(n=10)
    first = _run(fake)
    trending_calls, lookup_calls = len(fake.trending_calls), len(fake.lookup_calls)

    second = _run(fake)
    assert second == first
    assert (len(fake.trending_calls), len(fake.lookup_calls)) == (trending_calls, lookup_calls)


def test_a_smaller_limit_after_a_bigger_one_is_still_a_cache_hit():
    fake = FakeOpenLibrary(n=30)
    _run(fake, limit=15)
    calls = len(fake.lookup_calls)
    assert len(_run(fake, limit=3)) == 3
    assert len(fake.lookup_calls) == calls  # limit trims the cached list; it isn't part of the key


def test_cache_expires_after_an_hour_and_rebuilds():
    fake = FakeOpenLibrary(n=5)
    clock = [1000.0]
    with patch.object(open_library, "_now", lambda: clock[0]):
        _run(fake)
        clock[0] += 3599
        _run(fake)
        assert len(fake.trending_calls) == 1  # 59m59s: still cached

        clock[0] += 2  # now past the hour
        _run(fake)
        assert len(fake.trending_calls) == 2


def test_concurrent_cold_requests_share_one_rebuild():
    fake = FakeOpenLibrary(n=10)
    fake.lookup_delay = 0.05
    results = []

    with patch.object(open_library, "_fetch", fake):
        threads = [threading.Thread(target=lambda: results.append(open_library.trending())) for _ in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]

    assert len(results) == 6 and all(len(r) == 10 for r in results)
    assert len(fake.trending_calls) == 1  # one rebuild between all six, not six
    assert len(fake.lookup_calls) == 10


# --- through the real route ---------------------------------------------------


def test_trending_route_returns_total_pages_on_every_item(club):
    fake = FakeOpenLibrary(n=8, pages={f"OL{i}W": (None if i % 2 else 200 + i) for i in range(1, 9)})
    with patch.object(open_library, "_fetch", fake):
        r = club.client.get("/books/trending", headers=club.h("Ann"))
    assert r.status_code == 200
    body = r.json()
    assert [b["title"] for b in body] == ["Book 2", "Book 4", "Book 6", "Book 8"]
    assert all(isinstance(b["total_pages"], int) for b in body)
    assert set(body[0]) == {"open_library_id", "title", "author", "cover_url", "total_pages"}  # same shape as /search


def test_trending_route_turns_a_total_upstream_failure_into_a_502(club):
    fake = FakeOpenLibrary(n=3, pages={f"OL{i}W": OpenLibraryError("down") for i in range(1, 4)})
    with patch.object(open_library, "_fetch", fake):
        r = club.client.get("/books/trending", headers=club.h("Ann"))
    assert r.status_code == 502
