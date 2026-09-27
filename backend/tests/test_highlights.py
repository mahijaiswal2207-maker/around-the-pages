from tests.conftest import Club


def _pick(club) -> dict:
    return club.start_pick("Ann", club.book("Ann")["id"])


# --- POST /uploads/signature --------------------------------------------------


def test_signature_requires_a_valid_user(club):
    assert club.client.post("/uploads/signature").status_code == 401


def test_signature_is_a_clear_503_when_cloudinary_isnt_configured(club, cloudinary_unconfigured):
    r = club.client.post("/uploads/signature", headers=club.h("Ann"))
    assert r.status_code == 503
    assert "cloudinary" in r.json()["detail"].lower()


def test_signature_returns_signed_params_when_configured(club, cloudinary_settings):
    r = club.client.post("/uploads/signature", headers=club.h("Ann"))
    assert r.status_code == 200
    body = r.json()
    assert body["cloud_name"] == "test-cloud"
    assert body["api_key"] == "test-key"
    assert body["folder"] == "book-club-highlights"
    assert len(body["signature"]) == 40


# --- POST /picks/{pick_id}/highlights -------------------------------------------


def test_create_highlight_requires_cloudinary_configured_and_a_matching_url(club, cloudinary_unconfigured):
    pick = _pick(club)
    # Cloudinary isn't configured in this test - any URL should be refused, even
    # one that would otherwise look plausible.
    r = club.client.post(
        f"/picks/{pick['id']}/highlights",
        json={"image_url": "https://res.cloudinary.com/whatever/image/upload/x.jpg"},
        headers=club.h("Ann"),
    )
    assert r.status_code == 422
    assert "doesn't look like" in r.json()["detail"].lower()


def test_create_highlight_rejects_a_url_from_a_different_cloud(club, cloudinary_settings):
    pick = _pick(club)
    r = club.client.post(
        f"/picks/{pick['id']}/highlights",
        json={"image_url": "https://res.cloudinary.com/someone-elses-cloud/image/upload/x.jpg"},
        headers=club.h("Ann"),
    )
    assert r.status_code == 422


def test_create_and_list_highlight(club, cloudinary_settings):
    pick = _pick(club)
    h = club.highlight("Ann", pick["id"], "test-cloud", caption="Loved this line", page_number=42)
    assert h["caption"] == "Loved this line"
    assert h["page_number"] == 42
    assert h["user"]["name"] == "Ann"
    assert h["pick_id"] == pick["id"]

    listed = club.client.get(f"/picks/{pick['id']}/highlights", headers=club.h("Ben")).json()
    assert len(listed) == 1 and listed[0]["id"] == h["id"]


def test_highlight_uploader_is_always_the_caller_never_the_request_body(club, cloudinary_settings):
    # HighlightCreate has no user_id field, so this is silently ignored - but
    # assert it explicitly, since "never trust a client-supplied identity" is a
    # rule the whole app relies on (see app/deps.py).
    pick = _pick(club)
    r = club.client.post(
        f"/picks/{pick['id']}/highlights",
        json={
            "image_url": "https://res.cloudinary.com/test-cloud/image/upload/x.jpg",
            "user_id": club.users["Ben"]["user_id"],
        },
        headers=club.h("Ann"),
    )
    assert r.status_code == 201
    assert r.json()["user"]["name"] == "Ann"  # not Ben, whatever the body said

    # The create response alone doesn't prove what was actually *persisted*: the
    # route sets `highlight.user = user` on the in-memory object as a response-
    # shaping shortcut (avoids a refetch - see the comment above it), so the
    # response would say "Ann" even if the wrong id had been written to the
    # database. Re-fetch through a separate request (a real query + join, not
    # that shortcut) to confirm the row itself is right.
    listed = club.client.get(f"/picks/{pick['id']}/highlights", headers=club.h("Ann")).json()
    assert listed[0]["user"]["name"] == "Ann"


def test_caption_and_page_number_are_optional_and_caption_is_trimmed(club, cloudinary_settings):
    pick = _pick(club)
    bare = club.highlight("Ann", pick["id"], "test-cloud")
    assert bare["caption"] is None and bare["page_number"] is None

    blank = club.highlight("Ann", pick["id"], "test-cloud", caption="   ")
    assert blank["caption"] is None  # whitespace-only collapses to no caption


def test_page_number_must_be_positive(club, cloudinary_settings):
    pick = _pick(club)
    for bad in (0, -5):
        r = club.client.post(
            f"/picks/{pick['id']}/highlights",
            json={"image_url": "https://res.cloudinary.com/test-cloud/image/upload/x.jpg", "page_number": bad},
            headers=club.h("Ann"),
        )
        assert r.status_code == 422


def test_highlights_are_most_recent_first(club, cloudinary_settings):
    pick = _pick(club)
    first = club.highlight("Ann", pick["id"], "test-cloud", caption="first")
    second = club.highlight("Ben", pick["id"], "test-cloud", caption="second")
    listed = club.client.get(f"/picks/{pick['id']}/highlights", headers=club.h("Ann")).json()
    assert [h["id"] for h in listed] == [second["id"], first["id"]]


def test_highlights_require_group_membership(club, engine, cloudinary_settings):
    pick = _pick(club)
    other = Club(club.client, engine, "Other")
    other.join("Outsider")
    h = other.h("Outsider")
    assert club.client.get(f"/picks/{pick['id']}/highlights", headers=h).status_code == 403
    assert club.client.post(
        f"/picks/{pick['id']}/highlights",
        json={"image_url": "https://res.cloudinary.com/test-cloud/image/upload/x.jpg"},
        headers=h,
    ).status_code == 403


# --- DELETE /highlights/{id} ----------------------------------------------------


def test_delete_own_highlight(club, cloudinary_settings):
    pick = _pick(club)
    h = club.highlight("Ann", pick["id"], "test-cloud")
    r = club.client.delete(f"/highlights/{h['id']}", headers=club.h("Ann"))
    assert r.status_code == 204
    assert club.client.get(f"/picks/{pick['id']}/highlights", headers=club.h("Ann")).json() == []


def test_cannot_delete_someone_elses_highlight(club, cloudinary_settings):
    pick = _pick(club)
    h = club.highlight("Ann", pick["id"], "test-cloud")
    r = club.client.delete(f"/highlights/{h['id']}", headers=club.h("Ben"))
    assert r.status_code == 403
    assert len(club.client.get(f"/picks/{pick['id']}/highlights", headers=club.h("Ann")).json()) == 1


def test_delete_requires_group_membership_before_ownership(club, engine, cloudinary_settings):
    pick = _pick(club)
    h = club.highlight("Ann", pick["id"], "test-cloud")
    other = Club(club.client, engine, "Other")
    other.join("Outsider")
    r = club.client.delete(f"/highlights/{h['id']}", headers=other.h("Outsider"))
    assert r.status_code == 403  # not a member at all, not just "not the owner"


def test_delete_unknown_highlight_is_404(club):
    assert club.client.delete("/highlights/9999", headers=club.h("Ann")).status_code == 404


def test_delete_requires_a_valid_user(club, cloudinary_settings):
    pick = _pick(club)
    h = club.highlight("Ann", pick["id"], "test-cloud")
    assert club.client.delete(f"/highlights/{h['id']}").status_code == 401
