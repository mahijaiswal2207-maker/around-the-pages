"""Spoiler gating is the trickiest rule in the API, so it gets the most tests."""

from tests.conftest import Club


def _post(club, who, pick_id, content="hi", spoiler=False):
    r = club.client.post(
        f"/picks/{pick_id}/comments",
        json={"content": content, "spoiler_flag": spoiler},
        headers=club.h(who),
    )
    assert r.status_code == 201, r.text
    return r.json()


def _list(club, who, pick_id):
    r = club.client.get(f"/picks/{pick_id}/comments", headers=club.h(who))
    assert r.status_code == 200
    return r.json()


def _setup(club):
    pick = club.start_pick("Ann", club.book("Ann", pages=400)["id"])
    return pick["id"]


def test_post_and_list_in_order(club):
    pid = _setup(club)
    _post(club, "Ann", pid, "first")
    _post(club, "Ben", pid, "second")
    comments = _list(club, "Ann", pid)
    assert [c["content"] for c in comments] == ["first", "second"]
    assert comments[0]["user"]["name"] == "Ann"
    assert not any(c["is_gated"] for c in comments)


def test_comment_snapshots_authors_page_at_posting(club):
    pid = _setup(club)
    club.set_page("Ann", pid, 150)
    c = _post(club, "Ann", pid, spoiler=True)
    assert c["author_page_at_post"] == 150

    club.set_page("Ann", pid, 300)  # reading on later must not rewrite history
    assert _list(club, "Ann", pid)[0]["author_page_at_post"] == 150


def test_spoiler_is_gated_for_a_viewer_who_is_behind(club):
    pid = _setup(club)
    club.set_page("Ann", pid, 200)
    _post(club, "Ann", pid, "the butler did it", spoiler=True)
    club.set_page("Ben", pid, 50)

    (c,) = _list(club, "Ben", pid)
    assert c["is_gated"] is True
    assert c["content"] is None  # withheld by the server, not just hidden by the UI
    assert c["spoiler_flag"] is True and c["author_page_at_post"] == 200


def test_spoiler_is_visible_once_viewer_catches_up(club):
    pid = _setup(club)
    club.set_page("Ann", pid, 200)
    _post(club, "Ann", pid, "the butler did it", spoiler=True)

    club.set_page("Ben", pid, 199)
    assert _list(club, "Ben", pid)[0]["is_gated"] is True
    club.set_page("Ben", pid, 200)  # equal to the author's page: not behind
    (c,) = _list(club, "Ben", pid)
    assert c["is_gated"] is False and c["content"] == "the butler did it"


def test_viewer_with_no_progress_counts_as_page_zero(club):
    pid = _setup(club)
    club.set_page("Ann", pid, 10)
    _post(club, "Ann", pid, "spoiler", spoiler=True)
    assert _list(club, "Ben", pid)[0]["is_gated"] is True  # Ben has no progress row


def test_spoiler_posted_at_page_zero_is_never_gated(club):
    pid = _setup(club)
    _post(club, "Ann", pid, "just started", spoiler=True)  # Ann is on page 0
    assert _list(club, "Ben", pid)[0]["is_gated"] is False  # nobody is behind page 0


def test_non_spoiler_comments_are_never_gated(club):
    pid = _setup(club)
    club.set_page("Ann", pid, 350)
    _post(club, "Ann", pid, "loving it", spoiler=False)
    assert _list(club, "Ben", pid)[0]["is_gated"] is False


def test_authors_always_see_their_own_spoilers(club):
    pid = _setup(club)
    club.set_page("Ann", pid, 300)
    _post(club, "Ann", pid, "mine", spoiler=True)
    club.set_page("Ann", pid, 100)  # even if the author later moves *back*
    (c,) = _list(club, "Ann", pid)
    assert c["is_gated"] is False and c["content"] == "mine"


def test_reveal_returns_full_text_of_a_gated_comment(club):
    pid = _setup(club)
    club.set_page("Ann", pid, 200)
    posted = _post(club, "Ann", pid, "the butler did it", spoiler=True)
    assert _list(club, "Ben", pid)[0]["content"] is None

    r = club.client.get(f"/comments/{posted['id']}", headers=club.h("Ben"))
    assert r.status_code == 200
    assert r.json()["content"] == "the butler did it"
    assert club.client.get("/comments/9999", headers=club.h("Ben")).status_code == 404


def test_comments_are_private_to_the_group(club, engine):
    pid = _setup(club)
    posted = _post(club, "Ann", pid, "private")
    other = Club(club.client, engine, "Other")
    other.join("Outsider")
    h = other.h("Outsider")
    assert club.client.get(f"/picks/{pid}/comments", headers=h).status_code == 403
    assert club.client.post(f"/picks/{pid}/comments", json={"content": "x"}, headers=h).status_code == 403
    assert club.client.get(f"/comments/{posted['id']}", headers=h).status_code == 403


def test_blank_comment_rejected(club):
    pid = _setup(club)
    r = club.client.post(f"/picks/{pid}/comments", json={"content": "   "}, headers=club.h("Ann"))
    assert r.status_code == 422
