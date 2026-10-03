"""Test fixtures. Tests run against a real Postgres, not SQLite or mocks, because the
behaviour worth testing (partial unique index, ON CONFLICT upserts, composite keys)
is database behaviour.

Set TEST_DATABASE_URL to a throwaway database. The suite creates and DROPS all tables
in it, so it refuses to run against any database whose name doesn't contain "test".
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import app
from app.models import EmailVerificationToken, PasswordResetToken, User
from app.schemas.auth import SECURITY_QUESTIONS
from app.services import open_library

# Read via Settings so TEST_DATABASE_URL can come from backend/.env or the environment.
TEST_DATABASE_URL = Settings().test_database_url


@pytest.fixture(scope="session")
def engine():
    db_name = make_url(TEST_DATABASE_URL).database or ""
    if "test" not in db_name:
        pytest.exit(f"Refusing to run: '{db_name}' doesn't look like a test database.")
    engine = create_engine(TEST_DATABASE_URL)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def _fresh_trending_cache():
    """open_library.trending() caches its list at module level for an hour, which
    outlives any one test - without this, whichever test ran first would decide
    what every later one saw."""
    open_library.clear_trending_cache()
    yield
    open_library.clear_trending_cache()


def _test_settings(**overrides) -> Settings:
    """A Settings instance that never reads real third-party credentials out of
    backend/.env, regardless of what a developer's own .env has configured for
    manual testing - a previous round's real Cloudinary account, and this
    round's real Resend account, have each independently ended up in a
    developer's own .env at different points, and a plain `Settings()` would
    otherwise pick them up and make tests fire real network requests (as
    happened here: registering a member used to attempt a real, failing POST to
    Resend on every single test that creates one - see docs/BUILD_NOTES.md).
    Callers layer their own overrides on top of these blanked-out defaults.
    """
    defaults = {
        "cloudinary_cloud_name": "",
        "cloudinary_api_key": "",
        "cloudinary_api_secret": "",
        "resend_api_key": "",
        "from_email": "",
        # ON here even though the app's own default is OFF (see app/config.py):
        # Club.join() and most of the auth suite exercise register -> verify ->
        # log in, which only exists with email features on. The flag's off
        # behaviour (and the real default) is covered by test_email_features.py,
        # which switches it explicitly via set_email_features.
        "email_features_enabled": True,
    }
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.fixture
def client(engine):
    """A TestClient wired to the test DB, with every table emptied before each test."""
    with engine.begin() as conn:
        tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))

    Session = sessionmaker(bind=engine, expire_on_commit=False)

    def override_get_db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: _test_settings()
    # https, not http: the auth cookie is Secure (see app/routers/auth.py), and a
    # Secure cookie is only ever stored/resent by an http client - including
    # httpx's, which is what TestClient wraps - over what it considers a secure
    # scheme. Verified directly (see docs/BUILD_NOTES.md) before relying on it:
    # base_url="http://testserver" silently drops the cookie on the very next
    # request, which looked like a 401 bug in *this test helper*, not a one-line
    # base_url fix, the first time it was tried.
    with TestClient(app, base_url="https://testserver") as c:
        yield c
    app.dependency_overrides.clear()


def read_verification_token(engine: Engine, email: str) -> str:
    """The real EmailVerificationToken a register/resend call just minted for this
    email - read straight from the database rather than "the email that was
    sent" (Resend isn't configured in tests; see app/services/email.py, which
    logs instead of sending when it isn't). Used by Club.join() for every
    fixture that needs an already-verified member, and directly by test_auth.py
    for the handful of tests that exercise verification as behaviour in its own
    right (an expired/unknown/already-used token, etc).
    """
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    with Session() as db:
        return db.execute(
            select(EmailVerificationToken.token)
            .join(User, User.id == EmailVerificationToken.user_id)
            .where(User.email == email)
        ).scalar_one()


def read_password_reset_token(engine: Engine, email: str) -> str:
    """Same idea as read_verification_token, for POST /auth/forgot-password's
    PasswordResetToken instead."""
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    with Session() as db:
        return db.execute(
            select(PasswordResetToken.token)
            .join(User, User.id == PasswordResetToken.user_id)
            .where(User.email == email)
        ).scalar_one()


class Club:
    """Test helper: a group plus a few members, each with a ready-made auth cookie
    header from a real register -> verify -> log in run through the actual routes.

    The group itself is created by whichever member joins first (group creation
    now requires being signed in - see routers/groups.py's create_group) - so
    `Club(client, engine); c.join("Ann"); c.join("Ben")` still reads exactly like
    it did before real auth: the first join() implicitly founds the club, every
    join() after that uses its invite code. No existing test file needed to
    change to accommodate that; only this class's internals did.
    """

    def __init__(self, client: TestClient, engine: Engine, name: str = "Test Club"):
        self.client = client
        self._engine = engine
        self.group_name = name
        self.group_id: int | None = None
        self.invite_code: str | None = None
        self.users: dict[str, dict] = {}

    def join(self, name: str, email: str | None = None) -> dict:
        """Register (+ verify + log in) a brand-new member, then either found the
        club (first call) or join it by invite code (every call after)."""
        email = email or f"{name.lower().replace(' ', '.')}@example.com"
        password = "correct horse battery staple"  # >= 8 chars; every member's is the same, nothing checks it

        r = self.client.post(
            "/auth/register",
            json={
                "email": email,
                "password": password,
                "name": name,
                "security_question": SECURITY_QUESTIONS[0],
                "security_answer": "the same test answer",
            },
        )
        assert r.status_code == 201, r.text

        # Verify through the real endpoint, with the real token the register route
        # minted - read straight out of the database rather than "the email that
        # was sent" (Resend isn't configured in tests; see app/services/email.py,
        # which logs instead of sending when it isn't - this reads the same row
        # that email would have linked to). test_auth.py separately exercises the
        # full register/verify/resend flow as behaviour in its own right; this is
        # just the fastest correct way to get a *verified* member for every other
        # test file's fixtures.
        token = read_verification_token(self._engine, email)
        v = self.client.post("/auth/verify-email", json={"token": token})
        assert v.status_code == 200, v.text

        login = self.client.post("/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        access_token = login.cookies.get("access_token")
        assert access_token, "login did not set an access_token cookie"
        # self.client is shared across every member this Club ever joins; without
        # this, its cookie jar would keep drifting to "whichever member logged in
        # most recently" and silently identify that member on any request a test
        # forgot to pass explicit headers=... to, masking exactly the kind of
        # ownership bug this test suite exists to catch. Every real request in
        # every test file already passes headers=club.h(name) explicitly, so nothing
        # is meant to rely on the jar - this just makes sure nothing accidentally can.
        self.client.cookies.clear()

        user_id = login.json()["id"]
        self.users[name] = {"user_id": user_id, "email": email, "access_token": access_token}
        headers = self.h(name)

        if self.group_id is None:
            group = self.client.post("/groups", json={"name": self.group_name}, headers=headers).json()
            self.group_id = group["id"]
            self.invite_code = group["invite_code"]
        else:
            joined = self.client.post(f"/groups/{self.invite_code}/join", headers=headers)
            assert joined.status_code == 200, joined.text

        return {"user_id": user_id, "name": name, "email": email}

    def h(self, name: str) -> dict:
        """Auth headers for a member who has joined - a raw Cookie header, not the
        shared client's own jar (see join()'s note on why), so any number of
        members can act independently through the one shared `self.client` within
        a single test, the same ergonomics club.h(name) always had."""
        return {"Cookie": f"access_token={self.users[name]['access_token']}"}

    def book(self, name: str, title: str = "Dune", pages: int | None = 400, ol_id=None) -> dict:
        payload = {"title": title, "author": "Frank Herbert", "total_pages": pages}
        if ol_id:
            payload["open_library_id"] = ol_id
        return self.client.post("/books", json=payload, headers=self.h(name)).json()

    def start_pick(self, name: str, book_id: int) -> dict:
        r = self.client.post(
            f"/groups/{self.group_id}/picks", json={"book_id": book_id}, headers=self.h(name)
        )
        assert r.status_code == 201, r.text
        return r.json()

    def set_page(self, name: str, pick_id: int, page: int) -> None:
        r = self.client.put(
            f"/picks/{pick_id}/progress", json={"current_page": page}, headers=self.h(name)
        )
        assert r.status_code == 200, r.text

    def finish(self, name: str, pick_id: int, finished: bool = True) -> dict:
        r = self.client.put(
            f"/picks/{pick_id}/progress", json={"finished": finished}, headers=self.h(name)
        )
        assert r.status_code == 200, r.text
        return r.json()

    def pick_status(self, pick_id: int, *, as_: str = "Ann") -> str:
        return self.client.get(f"/picks/{pick_id}", headers=self.h(as_)).json()["status"]

    def highlight(self, name: str, pick_id: int, cloud_name: str, **fields) -> dict:
        """A highlight with a well-formed, matching-cloud image_url (see
        cloudinary_settings below - creating one for real requires Cloudinary to
        look "configured" for the request)."""
        payload = {
            "image_url": f"https://res.cloudinary.com/{cloud_name}/image/upload/v1/book-club-highlights/test.jpg",
            **fields,
        }
        r = self.client.post(f"/picks/{pick_id}/highlights", json=payload, headers=self.h(name))
        assert r.status_code == 201, r.text
        return r.json()


@pytest.fixture
def club(client, engine) -> Club:
    """A group with two members, Ann and Ben, already joined."""
    c = Club(client, engine)
    c.join("Ann")
    c.join("Ben")
    return c


def _override_settings(**overrides):
    """Shared machinery for the fixtures below: force a specific Settings instance
    for the duration of one test, still starting from _test_settings' safe
    (no-real-credentials) defaults rather than a bare `Settings(**overrides)`,
    which would let anything these overrides don't mention fall through to
    backend/.env again."""
    test_settings = _test_settings(**overrides)
    app.dependency_overrides[get_settings] = lambda: test_settings
    yield test_settings
    # `client` fixture still runs first/tears down last around this, hence
    # `.pop(..., None)` rather than `del` - the override may already be gone.
    app.dependency_overrides.pop(get_settings, None)


@pytest.fixture
def set_email_features(client):
    """Returns a function that flips EMAIL_FEATURES_ENABLED for the rest of the test
    - callable mid-test, so a scenario can register while it's on and then switch
    it off (or the reverse). The `client` fixture's teardown clears the override."""

    def _set(enabled: bool) -> None:
        app.dependency_overrides[get_settings] = lambda: _test_settings(email_features_enabled=enabled)

    return _set


@pytest.fixture
def production_settings(client):
    """Forces ENVIRONMENT=production for one test, so the auth cookie comes back
    None/Secure instead of the Lax/not-Secure default - see Settings.cookie_samesite/
    cookie_secure in app/config.py."""
    yield from _override_settings(environment="production")


@pytest.fixture
def cloudinary_settings(client):
    """Makes Cloudinary look configured, so routes that need it (creating a
    highlight, getting an upload signature) can be exercised without a real
    account and without depending on whatever's actually in backend/.env."""
    yield from _override_settings(
        cloudinary_cloud_name="test-cloud", cloudinary_api_key="test-key", cloudinary_api_secret="test-secret"
    )


@pytest.fixture
def cloudinary_unconfigured(client):
    """The opposite of cloudinary_settings: forces the "not set up yet" state,
    for tests of that fallback - needed because a real .env (like a developer's
    own, with a real Cloudinary account wired up for manual testing) would
    otherwise make those tests fail for an environment-specific reason."""
    yield from _override_settings(
        cloudinary_cloud_name="", cloudinary_api_key="", cloudinary_api_secret=""
    )
