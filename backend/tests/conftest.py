"""Test fixtures. Tests run against a real Postgres, not SQLite or mocks, because the
behaviour worth testing (partial unique index, ON CONFLICT upserts, composite keys)
is database behaviour.

Set TEST_DATABASE_URL to a throwaway database. The suite creates and DROPS all tables
in it, so it refuses to run against any database whose name doesn't contain "test".
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import app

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
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


class Club:
    """Test helper: a group plus a few members, each with ready-made auth headers."""

    def __init__(self, client: TestClient, name: str = "Test Club"):
        self.client = client
        group = client.post("/groups", json={"name": name}).json()
        self.group_id = group["id"]
        self.invite_code = group["invite_code"]
        self.users: dict[str, dict] = {}

    def join(self, name: str) -> dict:
        body = self.client.post(f"/groups/{self.invite_code}/join", json={"name": name}).json()
        self.users[name] = body
        return body

    def h(self, name: str) -> dict:
        """Auth headers for a member who has joined."""
        return {"X-User-Id": str(self.users[name]["user_id"])}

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
def club(client) -> Club:
    """A group with two members, Ann and Ben, already joined."""
    c = Club(client)
    c.join("Ann")
    c.join("Ben")
    return c


def _override_settings(**overrides):
    """Shared machinery for the two fixtures below: force a specific Settings
    instance for the duration of one test, regardless of what's actually in
    backend/.env (a developer's real .env may well have real Cloudinary
    credentials in it - tests should never depend on that either way)."""
    test_settings = Settings(**overrides)
    app.dependency_overrides[get_settings] = lambda: test_settings
    yield test_settings
    # `client` fixture still runs first/tears down last around this, hence
    # `.pop(..., None)` rather than `del` - the override may already be gone.
    app.dependency_overrides.pop(get_settings, None)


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
    yield from _override_settings(cloudinary_cloud_name="", cloudinary_api_key="", cloudinary_api_secret="")
