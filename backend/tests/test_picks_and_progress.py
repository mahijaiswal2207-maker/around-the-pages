from tests.conftest import Club


def test_create_current_pick_sets_started_at(club):
    book = club.book("Ann")
    pick = club.start_pick("Ann", book["id"])
    assert pick["status"] == "current"
    assert pick["started_at"] is not None and pick["finished_at"] is None
    assert pick["book"]["title"] == "Dune"


def test_a_group_can_have_multiple_current_picks_at_once(club):
    # There is deliberately no "one current pick per group" rule: starting a
    # second (or third) current book never touches the first one.
    one = club.start_pick("Ann", club.book("Ann", "One")["id"])
    two = club.start_pick("Ben", club.book("Ben", "Two")["id"])
    three = club.start_pick("Ann", club.book("Ann", "Three")["id"])

    current = club.client.get(
        f"/groups/{club.group_id}/picks", params={"status": "current"}, headers=club.h("Ann")
    ).json()
    assert {p["id"] for p in current} == {one["id"], two["id"], three["id"]}
    assert all(p["status"] == "current" for p in current)


def test_pick_with_unknown_book_is_404(club):
    r = club.client.post(
        f"/groups/{club.group_id}/picks", json={"book_id": 9999}, headers=club.h("Ann")
    )
    assert r.status_code == 404


def test_marking_a_pick_past_directly_still_works(club):
    # PATCH /picks/{id} can still set status by hand (used by History/Highlights
    # tests as a quick fixture, and kept as a general-purpose edit) - it's just no
    # longer how the frontend moves a pick to History day to day; see the
    # "completion" tests further down in this file for the automatic
    # per-member-finished mechanism that is.
    first = club.start_pick("Ann", club.book("Ann", "One")["id"])
    r = club.client.patch(f"/picks/{first['id']}", json={"status": "past"}, headers=club.h("Ann"))
    assert r.status_code == 200
    assert r.json()["status"] == "past" and r.json()["finished_at"] is not None  # defaulted to now


def test_reopening_a_past_pick_no_longer_conflicts_with_an_existing_current_one(club):
    first = club.start_pick("Ann", club.book("Ann", "One")["id"])
    club.client.patch(f"/picks/{first['id']}", json={"status": "past"}, headers=club.h("Ann"))
    club.start_pick("Ann", club.book("Ann", "Two")["id"])
    r = club.client.patch(f"/picks/{first['id']}", json={"status": "current"}, headers=club.h("Ann"))
    assert r.status_code == 200
    assert r.json()["status"] == "current"


def test_list_picks_filters_by_status(club):
    old = club.start_pick("Ann", club.book("Ann", "Old")["id"])
    club.client.patch(f"/picks/{old['id']}", json={"status": "past"}, headers=club.h("Ann"))
    club.start_pick("Ann", club.book("Ann", "New")["id"])

    def titles(status=None):
        params = {"status": status} if status else {}
        r = club.client.get(f"/groups/{club.group_id}/picks", params=params, headers=club.h("Ann"))
        assert r.status_code == 200
        return [p["book"]["title"] for p in r.json()]

    assert titles("current") == ["New"]
    assert titles("past") == ["Old"]
    assert set(titles()) == {"Old", "New"}
    assert titles("nominated") == []
    assert club.client.get(
        f"/groups/{club.group_id}/picks", params={"status": "bogus"}, headers=club.h("Ann")
    ).status_code == 422


def test_update_dates_and_validation(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    r = club.client.patch(
        f"/picks/{pick['id']}",
        json={"started_at": "2026-03-01T00:00:00Z", "finished_at": "2026-02-01T00:00:00Z"},
        headers=club.h("Ann"),
    )
    assert r.status_code == 422  # finished before started
    r = club.client.patch(
        f"/picks/{pick['id']}", json={"started_at": "2026-03-01T00:00:00"}, headers=club.h("Ann")
    )
    assert r.status_code == 422  # naive datetimes are rejected


def test_picks_are_private_to_their_group(club, engine):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    other = Club(club.client, engine, "Other")
    other.join("Outsider")
    assert club.client.get(f"/picks/{pick['id']}", headers=other.h("Outsider")).status_code == 403
    assert club.client.patch(
        f"/picks/{pick['id']}", json={"status": "past"}, headers=other.h("Outsider")
    ).status_code == 403


# --- progress ----------------------------------------------------------------


def test_progress_lists_every_member_even_without_a_row(club):
    pick = club.start_pick("Ann", club.book("Ann", pages=400)["id"])
    r = club.client.get(f"/picks/{pick['id']}/progress", headers=club.h("Ann"))
    rows = r.json()
    assert [x["user"]["name"] for x in rows] == ["Ann", "Ben"]
    assert all(x["current_page"] == 0 and x["updated_at"] is None for x in rows)


def test_upsert_progress_creates_then_updates_partially(club):
    pick = club.start_pick("Ann", club.book("Ann", pages=400)["id"])
    url = f"/picks/{pick['id']}/progress"
    h = club.h("Ann")

    r = club.client.put(url, json={"current_page": 120, "thoughts_note": "slow start"}, headers=h)
    assert r.status_code == 200
    assert r.json()["current_page"] == 120 and r.json()["rating"] is None

    # Only the rating is sent: page and note are untouched.
    r = club.client.put(url, json={"rating": 4}, headers=h)
    assert r.json() == {**r.json(), "current_page": 120, "thoughts_note": "slow start", "rating": 4}

    # Explicit null clears the rating; omitting it (above) did not.
    r = club.client.put(url, json={"rating": None}, headers=h)
    assert r.json()["rating"] is None and r.json()["current_page"] == 120

    rows = club.client.get(url, headers=h).json()
    assert [x["current_page"] for x in rows] == [120, 0]  # Ben untouched; still one row for Ann


def test_progress_only_edits_the_callers_own_row(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    club.set_page("Ben", pick["id"], 50)
    rows = {x["user"]["name"]: x["current_page"] for x in club.client.get(
        f"/picks/{pick['id']}/progress", headers=club.h("Ann")).json()}
    assert rows == {"Ann": 0, "Ben": 50}


def test_progress_validation(club):
    pick = club.start_pick("Ann", club.book("Ann", pages=300)["id"])
    url, h = f"/picks/{pick['id']}/progress", club.h("Ann")
    assert club.client.put(url, json={"current_page": 301}, headers=h).status_code == 422
    assert club.client.put(url, json={"current_page": -1}, headers=h).status_code == 422
    assert club.client.put(url, json={"rating": 6}, headers=h).status_code == 422
    assert club.client.put(url, json={"rating": 0}, headers=h).status_code == 422
    assert club.client.put(url, json={"current_page": None}, headers=h).status_code == 422
    assert club.client.put(url, json={"current_page": 300}, headers=h).status_code == 200


def test_progress_when_page_count_unknown_has_no_upper_bound(club):
    pick = club.start_pick("Ann", club.book("Ann", pages=None)["id"])
    r = club.client.put(f"/picks/{pick['id']}/progress", json={"current_page": 5000}, headers=club.h("Ann"))
    assert r.status_code == 200


def test_can_rate_a_past_pick(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    club.client.patch(f"/picks/{pick['id']}", json={"status": "past"}, headers=club.h("Ann"))
    r = club.client.put(f"/picks/{pick['id']}/progress", json={"rating": 5}, headers=club.h("Ann"))
    assert r.status_code == 200 and r.json()["rating"] == 5


def test_empty_upsert_creates_a_row_without_error(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    r = club.client.put(f"/picks/{pick['id']}/progress", json={}, headers=club.h("Ann"))
    assert r.status_code == 200 and r.json()["current_page"] == 0


# --- per-member "finished", and the pick auto-completing once everyone has -----


def test_finished_defaults_false_for_a_member_with_no_progress_row(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    rows = {r["user"]["name"]: r for r in club.client.get(f"/picks/{pick['id']}/progress", headers=club.h("Ann")).json()}
    assert rows["Ben"]["finished"] is False and rows["Ben"]["finished_at"] is None


def test_marking_finished_sets_finished_at(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    result = club.finish("Ann", pick["id"])
    assert result["finished"] is True
    assert result["finished_at"] is not None


def test_unfinishing_clears_finished_at(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    club.finish("Ann", pick["id"])
    result = club.finish("Ann", pick["id"], finished=False)
    assert result["finished"] is False and result["finished_at"] is None


def test_finished_cannot_be_explicitly_null(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    r = club.client.put(f"/picks/{pick['id']}/progress", json={"finished": None}, headers=club.h("Ann"))
    assert r.status_code == 422


def test_pick_stays_current_until_everyone_has_finished(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    club.finish("Ann", pick["id"])
    assert club.pick_status(pick["id"]) == "current"  # Ben hasn't finished yet

    club.finish("Ben", pick["id"])
    assert club.pick_status(pick["id"]) == "past"


def test_completing_a_pick_sets_its_finished_at(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    club.finish("Ann", pick["id"])
    club.finish("Ben", pick["id"])
    got = club.client.get(f"/picks/{pick['id']}", headers=club.h("Ann")).json()
    assert got["status"] == "past" and got["finished_at"] is not None


def test_unfinishing_after_the_group_has_already_completed_does_not_reopen_it(club):
    # The completion check only ever moves a pick forward (current -> past). It's
    # a one-time trigger, not a continuously-enforced invariant - changing your
    # mind afterward doesn't un-finish the book for everyone else.
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    club.finish("Ann", pick["id"])
    club.finish("Ben", pick["id"])
    assert club.pick_status(pick["id"]) == "past"

    club.finish("Ann", pick["id"], finished=False)
    assert club.pick_status(pick["id"]) == "past"


def test_completion_check_is_scoped_to_one_pick_not_the_whole_group(club):
    # A group can have several current picks (Change 1) - finishing everyone on
    # one must never affect another current pick in the same group.
    pick_a = club.start_pick("Ann", club.book("Ann", "Book A")["id"])
    pick_b = club.start_pick("Ben", club.book("Ben", "Book B")["id"])

    club.finish("Ann", pick_a["id"])
    club.finish("Ben", pick_a["id"])
    assert club.pick_status(pick_a["id"]) == "past"
    assert club.pick_status(pick_b["id"]) == "current"  # untouched - nobody finished it

    club.finish("Ann", pick_b["id"])
    club.finish("Ben", pick_b["id"])
    assert club.pick_status(pick_b["id"]) == "past"


def test_a_member_who_joins_later_must_also_finish_before_it_completes(club):
    # Recalculated against *current* membership every time, not a snapshot taken
    # when the pick started: Cara joins partway through, after Ann has already
    # finished (but before Ben has), and the pick must wait for her too once she's
    # a member, not complete based on the membership that existed when it started.
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    club.finish("Ann", pick["id"])
    assert club.pick_status(pick["id"]) == "current"  # Ben hasn't finished yet

    club.join("Cara")
    club.finish("Ben", pick["id"])
    assert club.pick_status(pick["id"]) == "current"  # Ann + Ben finished, but Cara is now a member too

    club.finish("Cara", pick["id"])
    assert club.pick_status(pick["id"]) == "past"


def test_a_member_who_joins_after_the_pick_already_completed_does_not_reopen_it(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    club.finish("Ann", pick["id"])
    club.finish("Ben", pick["id"])
    assert club.pick_status(pick["id"]) == "past"

    club.join("Cara")
    assert club.pick_status(pick["id"]) == "past"  # already done; joining late doesn't reopen it


def test_finishing_has_no_effect_on_an_already_past_pick(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    club.client.patch(f"/picks/{pick['id']}", json={"status": "past"}, headers=club.h("Ann"))
    # Both members finish a pick that's already past by other means (e.g. a
    # manual PATCH) - the completion check is a no-op, not an error, and the
    # pick's own finished_at (set by that PATCH) is left alone.
    before = club.client.get(f"/picks/{pick['id']}", headers=club.h("Ann")).json()["finished_at"]
    club.finish("Ann", pick["id"])
    club.finish("Ben", pick["id"])
    after = club.client.get(f"/picks/{pick['id']}", headers=club.h("Ann")).json()
    assert after["status"] == "past" and after["finished_at"] == before
