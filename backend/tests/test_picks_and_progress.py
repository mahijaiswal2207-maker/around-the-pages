from tests.conftest import Club


def test_create_current_pick_sets_started_at(club):
    book = club.book("Ann")
    pick = club.start_pick("Ann", book["id"])
    assert pick["status"] == "current"
    assert pick["started_at"] is not None and pick["finished_at"] is None
    assert pick["book"]["title"] == "Dune"


def test_only_one_current_pick_per_group(club):
    club.start_pick("Ann", club.book("Ann", "One")["id"])
    r = club.client.post(
        f"/groups/{club.group_id}/picks",
        json={"book_id": club.book("Ann", "Two")["id"]},
        headers=club.h("Ann"),
    )
    assert r.status_code == 409

    # ...but a different group can have its own current pick.
    other = Club(club.client, "Other")
    other.join("Zed")
    other.start_pick("Zed", other.book("Zed")["id"])


def test_pick_with_unknown_book_is_404(club):
    r = club.client.post(
        f"/groups/{club.group_id}/picks", json={"book_id": 9999}, headers=club.h("Ann")
    )
    assert r.status_code == 404


def test_finishing_a_pick_frees_the_current_slot(club):
    first = club.start_pick("Ann", club.book("Ann", "One")["id"])
    r = club.client.patch(f"/picks/{first['id']}", json={"status": "past"}, headers=club.h("Ann"))
    assert r.status_code == 200
    assert r.json()["status"] == "past" and r.json()["finished_at"] is not None  # defaulted to now

    club.start_pick("Ben", club.book("Ben", "Two")["id"])  # allowed now


def test_reopening_a_past_pick_conflicts_with_existing_current(club):
    first = club.start_pick("Ann", club.book("Ann", "One")["id"])
    club.client.patch(f"/picks/{first['id']}", json={"status": "past"}, headers=club.h("Ann"))
    club.start_pick("Ann", club.book("Ann", "Two")["id"])
    r = club.client.patch(f"/picks/{first['id']}", json={"status": "current"}, headers=club.h("Ann"))
    assert r.status_code == 409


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


def test_picks_are_private_to_their_group(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    other = Club(club.client, "Other")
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
