from tests.conftest import Club


def _nominate(club, who, book_id):
    return club.client.post(
        f"/groups/{club.group_id}/nominations", json={"book_id": book_id}, headers=club.h(who)
    )


def _ballot(club, who):
    r = club.client.get(f"/groups/{club.group_id}/nominations", headers=club.h(who))
    assert r.status_code == 200
    return r.json()


def _vote(club, who, nomination_id, method="put"):
    return getattr(club.client, method)(
        f"/nominations/{nomination_id}/vote", headers=club.h(who)
    )


def test_nominate_and_list(club):
    r = _nominate(club, "Ann", club.book("Ann", "Dune")["id"])
    assert r.status_code == 201
    body = r.json()
    assert body["vote_count"] == 0 and body["has_voted"] is False
    assert body["nominator"]["name"] == "Ann" and body["book"]["title"] == "Dune"
    assert len(_ballot(club, "Ben")) == 1


def test_nominate_a_book_with_no_page_count(club):
    # Page count is optional at nomination time (Open Library often doesn't have
    # one, and the frontend no longer requires filling it in by hand): the whole
    # create-book -> nominate path has to work end to end with total_pages
    # omitted, not just accept it at the schema level in isolation.
    book = club.book("Ann", "Piranesi", pages=None)
    assert book["total_pages"] is None

    r = _nominate(club, "Ann", book["id"])
    assert r.status_code == 201
    assert r.json()["book"]["total_pages"] is None
    assert _ballot(club, "Ben")[0]["book"]["total_pages"] is None


def test_same_book_cannot_be_nominated_twice(club):
    book = club.book("Ann")
    assert _nominate(club, "Ann", book["id"]).status_code == 201
    assert _nominate(club, "Ben", book["id"]).status_code == 409
    assert _nominate(club, "Ann", 9999).status_code == 404


def test_vote_is_one_per_user_and_idempotent(club):
    nid = _nominate(club, "Ann", club.book("Ann")["id"]).json()["id"]

    assert _vote(club, "Ann", nid).json()["vote_count"] == 1
    again = _vote(club, "Ann", nid)  # double-click: still one vote, no error
    assert again.status_code == 200 and again.json()["vote_count"] == 1

    r = _vote(club, "Ben", nid).json()
    assert r["vote_count"] == 2 and r["has_voted"] is True


def test_unvote_and_has_voted_is_per_viewer(club):
    nid = _nominate(club, "Ann", club.book("Ann")["id"]).json()["id"]
    _vote(club, "Ann", nid)

    assert _ballot(club, "Ann")[0]["has_voted"] is True
    assert _ballot(club, "Ben")[0]["has_voted"] is False  # Ann's vote isn't Ben's

    r = _vote(club, "Ann", nid, "delete")
    assert r.status_code == 200 and r.json()["vote_count"] == 0 and r.json()["has_voted"] is False
    assert _vote(club, "Ann", nid, "delete").json()["vote_count"] == 0  # removing again is fine


def test_ballot_sorted_by_votes_then_nomination_order(club):
    a = _nominate(club, "Ann", club.book("Ann", "A")["id"]).json()["id"]
    b = _nominate(club, "Ann", club.book("Ann", "B")["id"]).json()["id"]
    c = _nominate(club, "Ann", club.book("Ann", "C")["id"]).json()["id"]
    _vote(club, "Ann", c)
    _vote(club, "Ben", c)
    _vote(club, "Ben", b)
    assert [n["id"] for n in _ballot(club, "Ann")] == [c, b, a]


def test_cannot_vote_across_groups(club, engine):
    nid = _nominate(club, "Ann", club.book("Ann")["id"]).json()["id"]
    other = Club(club.client, engine, "Other")
    other.join("Outsider")
    assert _vote(other, "Outsider", nid).status_code == 403
    assert club.client.get(
        f"/groups/{club.group_id}/nominations", headers=other.h("Outsider")
    ).status_code == 403


def test_promote_starts_the_book_and_clears_the_nomination(club):
    nid = _nominate(club, "Ann", club.book("Ann", "Dune")["id"]).json()["id"]
    _vote(club, "Ann", nid)

    r = club.client.post(f"/nominations/{nid}/promote", headers=club.h("Ben"))
    assert r.status_code == 201
    assert r.json()["status"] == "current" and r.json()["book"]["title"] == "Dune"
    assert _ballot(club, "Ann") == []  # nomination (and its votes) gone


def test_promote_is_allowed_alongside_an_existing_current_pick(club):
    # No "finish the current book first" rule: promoting a second (or third) book
    # never touches whatever's already current.
    existing = club.start_pick("Ann", club.book("Ann", "Current")["id"])
    nid = _nominate(club, "Ann", club.book("Ann", "Next")["id"]).json()["id"]
    r = club.client.post(f"/nominations/{nid}/promote", headers=club.h("Ann"))
    assert r.status_code == 201
    assert r.json()["status"] == "current"

    current_ids = {
        p["id"]
        for p in club.client.get(
            f"/groups/{club.group_id}/picks", params={"status": "current"}, headers=club.h("Ann")
        ).json()
    }
    assert current_ids == {existing["id"], r.json()["id"]}
    assert _ballot(club, "Ann") == []  # promoted nomination is gone, same as any other promote
