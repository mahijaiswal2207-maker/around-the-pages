import inspect
from unittest.mock import patch

import httpx

from app.schemas.book import BookCandidate
from app.services import open_library
from tests.conftest import Club, read_verification_token


def test_create_group_generates_invite_code_and_joins_the_creator(client, engine):
    # POST /groups now requires being signed in - see routers/groups.py - and
    # auto-joins the caller as the group's first member in the same request.
    founder = Club(client, engine, "unused")  # only used to get one verified, logged-in member
    founder.join("Ann")

    r = client.post("/groups", json={"name": "  Page   Turners "}, headers=founder.h("Ann"))
    assert r.status_code == 201
    body = r.json()
    assert body["name"] == "Page Turners"  # whitespace trimmed/collapsed
    assert len(body["invite_code"]) == 8

    members = client.get(f"/groups/{body['id']}/members", headers=founder.h("Ann")).json()
    assert [m["user"]["name"] for m in members] == ["Ann"]

    codes = {
        client.post("/groups", json={"name": f"Club {i}"}, headers=founder.h("Ann")).json()["invite_code"]
        for i in range(5)
    }
    assert len(codes) == 5


def test_create_group_requires_auth(client):
    assert client.post("/groups", json={"name": "No Session"}).status_code == 401


def test_group_names_are_unique_case_insensitively(client, engine):
    founder = Club(client, engine, "unused")
    founder.join("Ann")
    h = founder.h("Ann")

    first = client.post("/groups", json={"name": "Page Turners"}, headers=h)
    assert first.status_code == 201

    for variant in ["Page Turners", "PAGE TURNERS", "  page turners  "]:
        dupe = client.post("/groups", json={"name": variant}, headers=h)
        assert dupe.status_code == 409
        assert "already taken" in dupe.json()["detail"].lower()

    # Names only need to be unique from each other, not globally special.
    assert client.post("/groups", json={"name": "Page Turners Two"}, headers=h).status_code == 201


def test_lookup_by_invite_code_is_case_insensitive(client, engine):
    club = Club(client, engine, "Club")
    club.join("Ann")
    r = client.get(f"/groups/{club.invite_code.lower()}", headers=club.h("Ann"))
    assert r.status_code == 200 and r.json()["id"] == club.group_id
    assert client.get("/groups/NOPE1234", headers=club.h("Ann")).status_code == 404


def test_lookup_by_invite_code_requires_auth(client):
    assert client.get("/groups/NOPE1234").status_code == 401


def test_join_by_invite_code_links_the_real_account(client, engine):
    club = Club(client, engine)
    club.join("Ann")
    outsider = Club(client, engine, "unused")
    ben = outsider.join("Ben")  # registers/verifies/logs in Ben, joins no group yet

    r = client.post(f"/groups/{club.invite_code}/join", headers=outsider.h("Ben"))
    assert r.status_code == 200
    assert r.json()["id"] == club.group_id

    members = client.get(f"/groups/{club.group_id}/members", headers=club.h("Ann")).json()
    assert {m["user"]["name"] for m in members} == {"Ann", "Ben"}
    assert any(m["user"]["id"] == ben["user_id"] for m in members)


def test_join_by_invite_code_is_idempotent(client, engine):
    club = Club(client, engine)
    club.join("Ann")
    outsider = Club(client, engine, "unused")
    outsider.join("Ben")

    first = client.post(f"/groups/{club.invite_code}/join", headers=outsider.h("Ben"))
    second = client.post(f"/groups/{club.invite_code}/join", headers=outsider.h("Ben"))
    assert first.status_code == second.status_code == 200

    members = client.get(f"/groups/{club.group_id}/members", headers=club.h("Ann")).json()
    assert [m["user"]["name"] for m in members].count("Ben") == 1  # no duplicate row


def test_join_with_bad_code_or_no_auth(client, engine):
    club = Club(client, engine, "unused")
    club.join("Ann")
    assert client.post("/groups/NOPE1234/join", headers=club.h("Ann")).status_code == 404
    assert client.post(f"/groups/{club.invite_code}/join").status_code == 401  # no session


# --- GET /groups/mine --------------------------------------------------------


def test_my_groups_lists_every_group_the_caller_belongs_to(client, engine):
    a = Club(client, engine, "Club A")
    a.join("Ann")
    b = Club(client, engine, "Club B")
    b.join("Ben")

    # Ann joins Club B too, so she's now in two groups; Ben stays in just one.
    client.post(f"/groups/{b.invite_code}/join", headers=a.h("Ann"))

    ann_groups = client.get("/groups/mine", headers=a.h("Ann")).json()
    assert {g["name"] for g in ann_groups} == {"Club A", b.group_name}

    ben_groups = client.get("/groups/mine", headers=b.h("Ben")).json()
    assert [g["id"] for g in ben_groups] == [b.group_id]


def test_my_groups_is_empty_for_a_brand_new_account(client, engine):
    # Club.join() always creates or joins a group as part of setting up a member,
    # so getting a genuinely groupless-but-signed-in account means doing
    # register -> verify -> log in by hand here instead, stopping short of ever
    # calling a /groups route.
    email, password = "fresh@example.com", "correct horse battery staple"
    assert client.post(
        "/auth/register",
        json={
            "email": email,
            "password": password,
            "name": "Fresh",
            "security_question": "What city were you born in?",
            "security_answer": "somewhere",
        },
    ).status_code == 201
    token = read_verification_token(engine, email)
    assert client.post("/auth/verify-email", json={"token": token}).status_code == 200
    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    client.cookies.clear()  # same reasoning as Club.join(): don't let this leak into the shared jar

    r = client.get("/groups/mine", headers={"Cookie": f"access_token={login.cookies.get('access_token')}"})
    assert r.status_code == 200
    assert r.json() == []


def test_my_groups_requires_auth(client):
    assert client.get("/groups/mine").status_code == 401


def test_members_list_and_access_control(club, client, engine):
    members = client.get(f"/groups/{club.group_id}/members", headers=club.h("Ann")).json()
    assert [m["user"]["name"] for m in members] == ["Ann", "Ben"]

    assert client.get(f"/groups/{club.group_id}/members").status_code == 401  # no session
    assert (
        client.get(f"/groups/{club.group_id}/members", headers={"Cookie": "access_token=not-a-real-jwt"}).status_code
        == 401
    )  # garbage token

    other = Club(client, engine, "Other")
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
            cover_url="https://covers.openlibrary.org/b/id/1-M.jpg", total_pages=432,
        )
    ]
    with patch.object(open_library, "trending", return_value=candidates) as trending:
        r = club.client.get("/books/trending", headers=club.h("Ann"))
    assert r.status_code == 200
    assert r.json()[0]["title"] == "Atomic Habits"
    trending.assert_called_once_with(limit=15)  # the route's default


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
    # 30 is the ceiling: that's how many candidates trending() fetches to trim from.
    assert club.client.get("/books/trending", params={"limit": 30}, headers=club.h("Ann")).status_code == 200
    assert club.client.get("/books/trending", params={"limit": 31}, headers=club.h("Ann")).status_code == 422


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
