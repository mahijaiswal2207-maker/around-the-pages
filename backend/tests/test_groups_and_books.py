import inspect
from unittest.mock import patch

import httpx

from app.schemas.book import BookCandidate
from app.services import open_library
from tests.conftest import Club


def test_create_group_generates_invite_code(client):
    r = client.post("/groups", json={"name": "  Page   Turners "})
    assert r.status_code == 201
    body = r.json()
    assert body["name"] == "Page Turners"  # whitespace trimmed/collapsed
    assert len(body["invite_code"]) == 8

    codes = {client.post("/groups", json={"name": f"Club {i}"}).json()["invite_code"] for i in range(5)}
    assert len(codes) == 5


def test_group_names_are_unique_case_insensitively(client):
    first = client.post("/groups", json={"name": "Page Turners"})
    assert first.status_code == 201

    for variant in ["Page Turners", "PAGE TURNERS", "  page turners  "]:
        dupe = client.post("/groups", json={"name": variant})
        assert dupe.status_code == 409
        assert "already taken" in dupe.json()["detail"].lower()

    # Names only need to be unique from each other, not globally special.
    assert client.post("/groups", json={"name": "Page Turners Two"}).status_code == 201


def test_lookup_by_invite_code_is_case_insensitive(client):
    group = client.post("/groups", json={"name": "Club"}).json()
    r = client.get(f"/groups/{group['invite_code'].lower()}")
    assert r.status_code == 200 and r.json()["id"] == group["id"]
    assert client.get("/groups/NOPE1234").status_code == 404


# --- "forgot invite code" recovery ------------------------------------------


def test_forgot_code_lookup_finds_invite_code(client):
    club = Club(client, "Page Turners")
    club.join("Ann")

    r = club.client.get("/groups/lookup", params={"group_name": "page turners", "member_name": "ANN"})
    assert r.status_code == 200
    assert r.json()["invite_code"] == club.invite_code
    assert r.json()["name"] == "Page Turners"


def test_forgot_code_lookup_rejects_unknown_group_or_member_identically(client):
    club = Club(client, "Page Turners")
    club.join("Ann")

    no_group = club.client.get("/groups/lookup", params={"group_name": "Nope", "member_name": "Ann"})
    no_member = club.client.get(
        "/groups/lookup", params={"group_name": "Page Turners", "member_name": "Nobody"}
    )
    assert no_group.status_code == no_member.status_code == 404
    # Same message either way, so a guess can't be used to probe which groups exist.
    assert no_group.json()["detail"] == no_member.json()["detail"]


def test_forgot_code_lookup_does_not_leak_across_groups(client):
    a = Club(client, "Club A")
    a.join("Ann")
    b = Club(client, "Club B")
    b.join("Ben")

    # Ann is not a member of Club B.
    r = a.client.get("/groups/lookup", params={"group_name": "Club B", "member_name": "Ann"})
    assert r.status_code == 404


def test_forgot_code_lookup_requires_query_params(client):
    assert client.get("/groups/lookup").status_code == 422
    assert client.get("/groups/lookup", params={"group_name": "X"}).status_code == 422


def test_join_creates_user_and_returns_ids(client):
    club = Club(client)
    body = club.join("Ann")
    assert body["group_id"] == club.group_id
    assert body["rejoined"] is False
    assert body["user_id"] > 0


def test_join_with_existing_name_returns_same_user(client):
    club = Club(client)
    first = club.join("Ann")
    again = club.client.post(f"/groups/{club.invite_code}/join", json={"name": " ann "}).json()
    assert again["user_id"] == first["user_id"]
    assert again["rejoined"] is True

    members = client.get(f"/groups/{club.group_id}/members", headers=club.h("Ann")).json()
    assert len(members) == 1


def test_same_name_in_different_groups_are_different_users(client):
    a, b = Club(client, "A"), Club(client, "B")
    assert a.join("Sam")["user_id"] != b.join("Sam")["user_id"]


def test_join_with_bad_code_or_blank_name(client):
    assert client.post("/groups/NOPE1234/join", json={"name": "Ann"}).status_code == 404
    club = Club(client)
    assert client.post(f"/groups/{club.invite_code}/join", json={"name": "   "}).status_code == 422


def test_members_list_and_access_control(club, client):
    members = client.get(f"/groups/{club.group_id}/members", headers=club.h("Ann")).json()
    assert [m["user"]["name"] for m in members] == ["Ann", "Ben"]

    assert client.get(f"/groups/{club.group_id}/members").status_code == 401  # no header
    assert (
        client.get(f"/groups/{club.group_id}/members", headers={"X-User-Id": "99999"}).status_code
        == 401
    )  # unknown user

    other = Club(client, "Other")
    other.join("Outsider")
    r = client.get(f"/groups/{club.group_id}/members", headers=other.h("Outsider"))
    assert r.status_code == 403  # real user, wrong group


# --- books -----------------------------------------------------------------


def test_create_book_is_idempotent_on_open_library_id(club):
    first = club.client.post(
        "/books",
        json={"title": "Dune", "author": "Frank Herbert", "open_library_id": "OL1W"},
        headers=club.h("Ann"),
    )
    assert first.status_code == 201
    second = club.client.post(
        "/books",
        json={"title": "Dune (dup)", "author": "X", "open_library_id": "OL1W"},
        headers=club.h("Ben"),
    )
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["title"] == "Dune"  # the stored record isn't overwritten


def test_reposting_book_fills_missing_pages_but_never_overwrites(club):
    def post(pages):
        return club.client.post(
            "/books",
            json={"title": "T", "author": "A", "open_library_id": "OL2W", "total_pages": pages},
            headers=club.h("Ann"),
        ).json()

    assert post(None)["total_pages"] is None
    assert post(300)["total_pages"] == 300  # filled in
    assert post(999)["total_pages"] == 300  # not overwritten


def test_manual_books_without_open_library_id_are_never_merged(club):
    a = club.book("Ann", "One")
    b = club.book("Ann", "Two")
    assert a["id"] != b["id"]


def test_get_book_and_validation(club):
    book = club.book("Ann")
    assert club.client.get(f"/books/{book['id']}", headers=club.h("Ann")).json()["title"] == "Dune"
    assert club.client.get("/books/9999", headers=club.h("Ann")).status_code == 404
    bad = club.client.post(
        "/books",
        json={"title": "T", "author": "A", "cover_url": "javascript:alert(1)"},
        headers=club.h("Ann"),
    )
    assert bad.status_code == 422


def test_search_returns_candidates(club):
    candidates = [
        BookCandidate(
            open_library_id="OL27482W", title="The Hobbit", author="J.R.R. Tolkien",
            cover_url="https://covers.openlibrary.org/b/id/1-M.jpg", total_pages=310,
        )
    ]
    with patch.object(open_library, "search_by_title", return_value=candidates) as search:
        r = club.client.get("/books/search", params={"q": "hobbit"}, headers=club.h("Ann"))
    assert r.status_code == 200
    assert r.json()[0]["title"] == "The Hobbit" and r.json()[0]["total_pages"] == 310
    search.assert_called_once_with("hobbit")


def test_search_upstream_failure_is_502(club):
    with patch.object(open_library, "search_by_title", side_effect=open_library.OpenLibraryError("timeout")):
        r = club.client.get("/books/search", params={"q": "hobbit"}, headers=club.h("Ann"))
    assert r.status_code == 502
    assert "try again" in r.json()["detail"].lower()


def test_search_requires_user_and_query(club):
    assert club.client.get("/books/search", params={"q": "hobbit"}).status_code == 401
    assert club.client.get("/books/search", params={"q": "h"}, headers=club.h("Ann")).status_code == 422


def test_trending_returns_candidates(club):
    candidates = [
        BookCandidate(
            open_library_id="OL17930368W", title="Atomic Habits", author="James Clear",
            cover_url="https://covers.openlibrary.org/b/id/1-M.jpg", total_pages=None,
        )
    ]
    with patch.object(open_library, "trending", return_value=candidates) as trending:
        r = club.client.get("/books/trending", headers=club.h("Ann"))
    assert r.status_code == 200
    assert r.json()[0]["title"] == "Atomic Habits" and r.json()[0]["total_pages"] is None
    trending.assert_called_once_with(limit=20)  # the route's default


def test_trending_upstream_failure_is_502(club):
    with patch.object(open_library, "trending", side_effect=open_library.OpenLibraryError("timeout")):
        r = club.client.get("/books/trending", headers=club.h("Ann"))
    assert r.status_code == 502
    assert "try again" in r.json()["detail"].lower()
    assert "trending" in r.json()["detail"].lower()  # distinguishable from a /search 502


def test_trending_requires_user_and_respects_limit(club):
    assert club.client.get("/books/trending").status_code == 401

    with patch.object(open_library, "trending", return_value=[]) as trending:
        club.client.get("/books/trending", params={"limit": 5}, headers=club.h("Ann"))
    trending.assert_called_once_with(limit=5)

    assert club.client.get("/books/trending", params={"limit": 0}, headers=club.h("Ann")).status_code == 422
    assert club.client.get("/books/trending", params={"limit": 41}, headers=club.h("Ann")).status_code == 422


def test_search_and_trending_share_502_handling(club):
    # Both routes go through the same _open_library_call helper in the router (which
    # itself wraps the same _fetch in the service layer) - assert that by checking
    # they produce the identically-shaped error, not just the same status code.
    with patch.object(open_library, "search_by_title", side_effect=open_library.OpenLibraryError("down")):
        search_detail = club.client.get("/books/search", params={"q": "hobbit"}, headers=club.h("Ann")).json()["detail"]
    with patch.object(open_library, "trending", side_effect=open_library.OpenLibraryError("down")):
        trending_detail = club.client.get("/books/trending", headers=club.h("Ann")).json()["detail"]

    assert search_detail == "Open Library search is unavailable right now (down). Try again in a moment."
    assert trending_detail == "Open Library trending books is unavailable right now (down). Try again in a moment."


def test_open_library_mapping():
    doc = {
        "key": "/works/OL27482W",
        "title": "The Hobbit",
        "author_name": ["A", "B", "C"],
        "cover_i": 14627509,
        "number_of_pages_median": 310,
    }
    c = open_library._to_candidate(doc)
    assert c.open_library_id == "OL27482W"
    assert c.author == "A, B"  # capped at two
    assert c.cover_url == "https://covers.openlibrary.org/b/id/14627509-M.jpg"
    assert c.total_pages == 310

    sparse = open_library._to_candidate({"key": "/works/OL1W", "title": "Bare"})
    assert sparse.author == "Unknown author" and sparse.cover_url is None and sparse.total_pages is None
    assert open_library._to_candidate({"key": "/works/OL1W"}) is None  # no title: unusable


def test_search_and_trending_share_fetch_and_error_handling():
    # Both public functions go through the same private _fetch: assert that directly,
    # rather than via a status-code check, so this actually fails if a future edit
    # gives trending() its own copy of the timeout/exception-translation logic.
    search_src = inspect.getsource(open_library.search_by_title)
    trending_src = inspect.getsource(open_library.trending)
    assert "_fetch(" in search_src
    assert "_fetch(" in trending_src

    with patch("app.services.open_library.httpx.get", side_effect=httpx.ConnectTimeout("boom")):
        for call in (lambda: open_library.search_by_title("x"), lambda: open_library.trending()):
            try:
                call()
                assert False, "expected OpenLibraryError"
            except open_library.OpenLibraryError:
                pass
