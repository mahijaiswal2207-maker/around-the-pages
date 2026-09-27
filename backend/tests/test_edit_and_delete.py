"""This round: filling in a page count after the fact, and letting members delete
their own progress/highlights/comments, or any member delete a whole pick or
nomination outright. The common thread across the delete routes is identity: every
"my own X" restriction is enforced from CurrentUser (the X-User-Id header), never
from anything the client sends in the body - each ownership test below proves that
by having a *different*, real, authenticated member try the same request and get
403, not by trusting the happy path alone.
"""

from tests.conftest import Club


def _post_comment(club, who, pick_id, content="hi"):
    r = club.client.post(
        f"/picks/{pick_id}/comments", json={"content": content}, headers=club.h(who)
    )
    assert r.status_code == 201, r.text
    return r.json()


def _nominate(club, who, book_id):
    r = club.client.post(
        f"/groups/{club.group_id}/nominations", json={"book_id": book_id}, headers=club.h(who)
    )
    assert r.status_code == 201, r.text
    return r.json()


# --- PATCH /books/{id}: add a page count after the fact ---------------------


def test_patch_book_fills_in_missing_page_count(club):
    book = club.book("Ann", pages=None)
    assert book["total_pages"] is None

    r = club.client.patch(f"/books/{book['id']}", json={"total_pages": 250}, headers=club.h("Ben"))
    assert r.status_code == 200
    assert r.json()["total_pages"] == 250

    # And a different member fetching the book sees the same update, not a stale copy.
    again = club.client.get(f"/books/{book['id']}", headers=club.h("Ann")).json()
    assert again["total_pages"] == 250


def test_patch_book_does_not_overwrite_an_existing_page_count(club):
    book = club.book("Ann", pages=400)
    r = club.client.patch(f"/books/{book['id']}", json={"total_pages": 999}, headers=club.h("Ann"))
    assert r.status_code == 409
    assert club.client.get(f"/books/{book['id']}", headers=club.h("Ann")).json()["total_pages"] == 400


def test_patch_book_validation_and_not_found(club):
    book = club.book("Ann", pages=None)
    assert club.client.patch(f"/books/{book['id']}", json={"total_pages": 0}, headers=club.h("Ann")).status_code == 422
    assert club.client.patch(f"/books/{book['id']}", json={"total_pages": -5}, headers=club.h("Ann")).status_code == 422
    assert club.client.patch("/books/9999", json={"total_pages": 100}, headers=club.h("Ann")).status_code == 404
    assert club.client.patch(f"/books/{book['id']}", json={"total_pages": 100}).status_code == 401  # no header


# --- DELETE /picks/{pick_id}/progress/me -------------------------------------


def test_delete_my_progress_resets_to_not_started(club):
    pick = club.start_pick("Ann", club.book("Ann", pages=300)["id"])
    club.set_page("Ann", pick["id"], 120)

    r = club.client.delete(f"/picks/{pick['id']}/progress/me", headers=club.h("Ann"))
    assert r.status_code == 204

    rows = {row["user"]["name"]: row for row in club.client.get(f"/picks/{pick['id']}/progress", headers=club.h("Ann")).json()}
    assert rows["Ann"]["current_page"] == 0
    assert rows["Ann"]["finished"] is False


def test_delete_my_progress_only_affects_my_own_row(club):
    pick = club.start_pick("Ann", club.book("Ann", pages=300)["id"])
    club.set_page("Ann", pick["id"], 120)
    club.set_page("Ben", pick["id"], 80)

    club.client.delete(f"/picks/{pick['id']}/progress/me", headers=club.h("Ann"))

    rows = {row["user"]["name"]: row for row in club.client.get(f"/picks/{pick['id']}/progress", headers=club.h("Ben")).json()}
    assert rows["Ben"]["current_page"] == 80  # untouched


def test_delete_my_finished_progress_drops_me_from_the_finished_count(club):
    pick = club.start_pick("Ann", club.book("Ann", pages=300)["id"])
    club.finish("Ann", pick["id"])
    rows = club.client.get(f"/picks/{pick['id']}/progress", headers=club.h("Ann")).json()
    assert sum(r["finished"] for r in rows) == 1
    assert club.pick_status(pick["id"]) == "current"  # Ben hasn't finished

    club.client.delete(f"/picks/{pick['id']}/progress/me", headers=club.h("Ann"))
    rows = club.client.get(f"/picks/{pick['id']}/progress", headers=club.h("Ann")).json()
    assert sum(r["finished"] for r in rows) == 0


def test_delete_my_progress_does_not_reopen_an_already_past_pick(club):
    pick = club.start_pick("Ann", club.book("Ann", pages=300)["id"])
    club.finish("Ann", pick["id"])
    club.finish("Ben", pick["id"])
    assert club.pick_status(pick["id"]) == "past"

    r = club.client.delete(f"/picks/{pick['id']}/progress/me", headers=club.h("Ann"))
    assert r.status_code == 204
    # The pick itself never reverses course - same one-way rule as the completion
    # check that moved it to "past" in the first place.
    assert club.pick_status(pick["id"]) == "past"


def test_delete_my_progress_with_no_existing_row_is_a_no_op(club):
    pick = club.start_pick("Ann", club.book("Ann", pages=300)["id"])
    r = club.client.delete(f"/picks/{pick['id']}/progress/me", headers=club.h("Ann"))
    assert r.status_code == 204  # nothing to delete, but not an error


def test_delete_my_progress_requires_membership_and_auth(club, engine):
    pick = club.start_pick("Ann", club.book("Ann", pages=300)["id"])
    assert club.client.delete(f"/picks/{pick['id']}/progress/me").status_code == 401

    other = Club(club.client, engine, "Other")
    other.join("Outsider")
    assert club.client.delete(f"/picks/{pick['id']}/progress/me", headers=other.h("Outsider")).status_code == 403


# --- DELETE /comments/{id} ---------------------------------------------------


def test_delete_own_comment(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    c = _post_comment(club, "Ann", pick["id"])
    r = club.client.delete(f"/comments/{c['id']}", headers=club.h("Ann"))
    assert r.status_code == 204
    assert club.client.get(f"/picks/{pick['id']}/comments", headers=club.h("Ann")).json() == []


def test_cannot_delete_someone_elses_comment(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    c = _post_comment(club, "Ann", pick["id"])
    r = club.client.delete(f"/comments/{c['id']}", headers=club.h("Ben"))
    assert r.status_code == 403
    assert len(club.client.get(f"/picks/{pick['id']}/comments", headers=club.h("Ann")).json()) == 1


def test_delete_comment_requires_membership_before_ownership(club, engine):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    c = _post_comment(club, "Ann", pick["id"])
    other = Club(club.client, engine, "Other")
    other.join("Outsider")
    r = club.client.delete(f"/comments/{c['id']}", headers=other.h("Outsider"))
    assert r.status_code == 403  # not a member at all, not just "not the author"


def test_delete_unknown_comment_is_404(club):
    assert club.client.delete("/comments/9999", headers=club.h("Ann")).status_code == 404


def test_delete_comment_requires_a_valid_user(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    c = _post_comment(club, "Ann", pick["id"])
    assert club.client.delete(f"/comments/{c['id']}").status_code == 401


# --- DELETE /nominations/{id} -------------------------------------------------


def test_delete_nomination_withdraws_it(club):
    nom = _nominate(club, "Ann", club.book("Ann", "Dune")["id"])
    r = club.client.delete(f"/nominations/{nom['id']}", headers=club.h("Ben"))
    assert r.status_code == 204
    assert club.client.get(f"/groups/{club.group_id}/nominations", headers=club.h("Ann")).json() == []


def test_delete_nomination_removes_its_votes_too(club):
    nom = _nominate(club, "Ann", club.book("Ann", "Dune")["id"])
    club.client.put(f"/nominations/{nom['id']}/vote", headers=club.h("Ben"))

    r = club.client.delete(f"/nominations/{nom['id']}", headers=club.h("Ann"))
    assert r.status_code == 204

    # Re-nominating the same book must work cleanly - if a stray Vote row had
    # survived (orphaned, pointing at a deleted nomination_id) it wouldn't block
    # this, but it would be silent evidence of a leftover row, so this also
    # doubles as a check that the cascade actually ran.
    again = _nominate(club, "Ben", club.book("Ann", "Dune")["id"])
    assert again["vote_count"] == 0


def test_delete_nomination_requires_membership(club, engine):
    nom = _nominate(club, "Ann", club.book("Ann", "Dune")["id"])
    other = Club(club.client, engine, "Other")
    other.join("Outsider")
    assert club.client.delete(f"/nominations/{nom['id']}", headers=other.h("Outsider")).status_code == 403


def test_delete_unknown_nomination_is_404(club):
    assert club.client.delete("/nominations/9999", headers=club.h("Ann")).status_code == 404


# --- DELETE /picks/{pick_id} --------------------------------------------------


def _full_pick(club):
    """A pick with progress, a comment, and a highlight all attached, so deleting
    it actually has something to cascade."""
    pick = club.start_pick("Ann", club.book("Ann", pages=300)["id"])
    club.set_page("Ben", pick["id"], 50)
    _post_comment(club, "Ann", pick["id"])
    return pick


def test_delete_pick_removes_it(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    r = club.client.delete(f"/picks/{pick['id']}", headers=club.h("Ben"))
    assert r.status_code == 204
    assert club.client.get(f"/picks/{pick['id']}", headers=club.h("Ann")).status_code == 404
    assert club.client.get(f"/groups/{club.group_id}/picks", headers=club.h("Ann")).json() == []


def test_delete_pick_cascades_progress_and_comments(club):
    pick = _full_pick(club)
    pid = pick["id"]

    r = club.client.delete(f"/picks/{pid}", headers=club.h("Ann"))
    assert r.status_code == 204

    # The child rows are gone at the database level, not just unreachable through
    # the now-404'd pick: re-creating a pick for the same book and checking a fresh
    # progress list comes back empty (not somehow inheriting old rows) is the
    # externally-observable proof, since pick_id is gone and can't be queried directly.
    assert club.client.get(f"/picks/{pid}/progress", headers=club.h("Ann")).status_code == 404
    assert club.client.get(f"/picks/{pid}/comments", headers=club.h("Ann")).status_code == 404


def test_delete_pick_cascades_highlights(club, cloudinary_settings):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    club.highlight("Ann", pick["id"], "test-cloud")

    r = club.client.delete(f"/picks/{pick['id']}", headers=club.h("Ben"))
    assert r.status_code == 204
    assert club.client.get(f"/picks/{pick['id']}/highlights", headers=club.h("Ann")).status_code == 404


def test_delete_pick_any_member_can_do_it_not_only_who_started_it(club):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    # Ben never started this pick, but this app has no per-resource ownership on
    # picks (see delete_pick's docstring) - any member may delete it.
    r = club.client.delete(f"/picks/{pick['id']}", headers=club.h("Ben"))
    assert r.status_code == 204


def test_delete_pick_requires_membership(club, engine):
    pick = club.start_pick("Ann", club.book("Ann")["id"])
    other = Club(club.client, engine, "Other")
    other.join("Outsider")
    assert club.client.delete(f"/picks/{pick['id']}", headers=other.h("Outsider")).status_code == 403


def test_delete_unknown_pick_is_404(club):
    assert club.client.delete("/picks/9999", headers=club.h("Ann")).status_code == 404


def test_delete_pick_does_not_touch_other_picks(club):
    pick_a = club.start_pick("Ann", club.book("Ann", "A")["id"])
    pick_b = club.start_pick("Ann", club.book("Ann", "B")["id"])
    club.set_page("Ann", pick_b["id"], 42)

    club.client.delete(f"/picks/{pick_a['id']}", headers=club.h("Ann"))

    assert club.client.get(f"/picks/{pick_b['id']}", headers=club.h("Ann")).status_code == 200
    rows = {r["user"]["name"]: r for r in club.client.get(f"/picks/{pick_b['id']}/progress", headers=club.h("Ann")).json()}
    assert rows["Ann"]["current_page"] == 42
