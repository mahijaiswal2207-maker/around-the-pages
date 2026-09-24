# Around the Pages

A small web app for a book club, of any size, reading any number of books at once: see what everyone is reading and how far along they are, discuss each book without spoiling it for slower readers, share photos of quotes and passages worth remembering, look back at past books and everyone's ratings, and vote on what to read next.

- **Backend:** FastAPI, SQLAlchemy 2, Alembic, Postgres (`backend/`)
- **Frontend:** React 19, Vite, TypeScript, Tailwind CSS 4, TanStack Query (`frontend/`)

There are no accounts or passwords. Someone creates a club, gets an **invite code**, and friends join with the code plus a name. Lost the code? The join screen's "Forgot your invite code?" link looks it up from the club name and your name. See [How identity works](#how-identity-works-no-real-auth).

## Repository layout

```
backend/
  app/
    main.py            App entry point: CORS + mounting routers
    config.py          Settings from environment variables
    database.py        Engine, session, declarative Base
    models.py          SQLAlchemy models (the database shape)
    deps.py            Shared dependencies: "who is calling", "are they in this group"
    schemas/           Pydantic models (the API shape), one file per area
    routers/           One router per area: groups, books, picks, progress, comments, nominations, highlights, uploads
    services/          Open Library client, Cloudinary upload signing
  alembic/             Migrations (env.py reads the app's settings)
  tests/               pytest suite (runs against a real Postgres)
frontend/
  src/
    api/               fetch wrapper, TypeScript types, TanStack Query hooks
    pages/             Join, Dashboard, Discussion, History, Vote, Settings
    components/        Layout, route guard, and shared UI pieces
```

## Prerequisites

| Tool | Version | Notes |
| --- | --- | --- |
| Python | 3.11+ | Developed on 3.14 |
| Node.js | 20+ | Developed on 24 |
| PostgreSQL | 14+ | Developed on 16 |

## Environment variables

**Backend** (`backend/.env`, copy from `backend/.env.example`; real environment variables also work and take precedence):

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | yes | `postgresql+psycopg://localhost:5432/book_club` | Postgres connection string. `postgres://` and `postgresql://` URLs (what hosts usually give you) are accepted and rewritten to the psycopg v3 driver automatically. |
| `CORS_ORIGINS` | yes in production | `http://localhost:5173` | Comma-separated list of frontend origins allowed to call the API. |
| `OPEN_LIBRARY_USER_AGENT` | recommended | generic string | Open Library asks clients to identify themselves. Put a contact address in. |
| `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` | for photo highlights | blank | From a (free) [Cloudinary](https://cloudinary.com/console) account. Highlight photo uploads (Dashboard/History) go straight from the browser to Cloudinary; left blank, `POST /uploads/signature` returns a clear 503 instead of the feature silently failing. Nothing else in the app needs these. |
| `TEST_DATABASE_URL` | for tests only | `postgresql+psycopg://localhost:5432/book_club_test` | A **throwaway** database. The tests drop and recreate its tables. |

**Frontend** (`frontend/.env`, copy from `frontend/.env.example`):

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_API_URL` | `http://localhost:8000` | Base URL of the backend. Vite bakes it into the JavaScript **at build time**, so set it when you build, not after. |

## Running it locally

### 1. Create the databases

```bash
createdb book_club
createdb book_club_test   # only needed to run the tests
```

### 2. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then edit DATABASE_URL etc. if needed

alembic upgrade head          # create the tables (see "Migrations" below)
uvicorn app.main:app --reload # http://localhost:8000  (interactive docs at /docs)
```

### 3. Frontend (in a second terminal)

```bash
cd frontend
npm install
cp .env.example .env
npm run dev                   # http://localhost:5173
```

> **If port 5173 is already taken**, Vite quietly moves to the next free port (5174, ...). The API will then reject the browser's requests with a CORS error, because that origin isn't allowed. Add the new origin to `CORS_ORIGINS` (comma-separated) and restart the backend.

### 4. Use it

Open the frontend, choose **Start a new club**, and enter a club name and your name. Your invite code appears at the top of every page (click it to copy). Friends open the same site, enter the code and their name, and they're in.

## Migrations

Alembic reads the connection string from the app's own settings, so `DATABASE_URL` is the only thing to configure. Run these from `backend/`:

```bash
alembic upgrade head                                # apply all migrations
alembic revision --autogenerate -m "describe it"    # after changing app/models.py
alembic check                                       # exit non-zero if models and DB have drifted
alembic downgrade -1                                # undo the last migration
```

Always read an autogenerated migration before applying it. Autogenerate does not drop Postgres enum types on downgrade, for instance (the initial migration handles this by hand).

## Tests

```bash
cd backend
pytest
```

The suite runs against real Postgres because the guarantees that matter (one vote per user per nomination, atomic upserts, a group name that's actually unique) are database behaviour. It refuses to run against any database whose name doesn't contain `test`.

## API overview

Interactive documentation is served at `/docs` when the backend is running. All routes except those marked *public* require an `X-User-Id` header (the frontend adds it automatically) and only expose data for groups the caller belongs to.

| Area | Routes |
| --- | --- |
| Groups | `POST /groups` (*public*), `GET /groups/lookup?group_name=&member_name=` (*public*, "forgot invite code"), `GET /groups/{invite_code}` (*public*), `POST /groups/{invite_code}/join` (*public*), `GET /groups/{group_id}/members` |
| Books | `GET /books/search?q=`, `GET /books/trending?limit=` (Open Library's "trending today", for the Vote page's default view), `POST /books`, `GET /books/{id}`, `PATCH /books/{id}` (fill in a missing page count; 409 if already set) |
| Picks | `POST /groups/{group_id}/picks`, `GET /groups/{group_id}/picks?status=`, `GET /picks/{id}`, `PATCH /picks/{id}`, `DELETE /picks/{id}` (any member; cascades to its progress/comments/highlights) |
| Progress | `GET /picks/{id}/progress`, `PUT /picks/{id}/progress`, `DELETE /picks/{id}/progress/me` (own only) |
| Comments | `POST /picks/{id}/comments`, `GET /picks/{id}/comments`, `GET /comments/{id}` (reveal), `DELETE /comments/{id}` (own only) |
| Nominations | `POST /groups/{group_id}/nominations`, `GET /groups/{group_id}/nominations`, `PUT` / `DELETE /nominations/{id}/vote`, `POST /nominations/{id}/promote`, `DELETE /nominations/{id}` (withdraw; any member) |
| Highlights | `POST /picks/{id}/highlights`, `GET /picks/{id}/highlights`, `DELETE /highlights/{id}` (own only) |
| Uploads | `POST /uploads/signature` (signs a direct-to-Cloudinary upload; see below) |
| Meta | `GET /health` |

## Design decisions worth knowing

### How identity works (no real auth)

Joining is `POST /groups/{invite_code}/join` with `{ "name": "..." }`. The server creates a user (or returns the existing one if that name is already in the group) and responds with `user_id` and `group_id`, which the browser keeps in `localStorage`. Every later request sends `X-User-Id`.

This is deliberately lightweight, and it has a real limitation: **anyone who knows the invite code can join as any existing member by typing their name**, and anyone who learns a user's numeric id can act as them. That is fine for a private club with nothing sensitive in it. It is *not* fine for a public app. Group scoping still holds (knowing one club's code never exposes another club's data). If you ever need real security, `backend/app/deps.py` is the single place identity is resolved: swap it for sessions, JWTs or OAuth and the routers don't change. The reasoning is written up at the top of that file.

### Spoiler gating

A comment marked as a spoiler is hidden from a viewer when **the viewer's current page is behind the author's page at the time the comment was posted** (authors always see their own). The full reasoning is in `backend/app/routers/comments.py`. In brief:

- The author's page is **snapshotted onto the comment when it is posted** (`comments.author_page_at_post`). That column is an addition to the data model you specified, which had no way to know "the author's page at time of posting".
- A gated comment **stays in the list** with `is_gated: true` but **its text is withheld by the server** (`content: null`), so nothing is hidden by CSS alone. "Reveal anyway" is a separate request, `GET /comments/{id}`.
- Someone with no progress counts as page 0, and a spoiler posted at page 0 hides nothing from anyone. The comment box warns about this.

### Group names are unique, and what that means for existing data

`groups.name` is unique, case-insensitively (`Page Turners` and `page turners` collide), enforced by a functional index (`uq_groups_name_lower` on `lower(name)`), not just an application-level check — two people submitting the same name at the same moment still can't both succeed. This is also what makes the "forgot invite code" lookup safe: matching a group by name only returns the right group because there can only ever be one.

Migration `0002` adds that index. If it's ever run against a database that already has duplicate group names, **it refuses to run**: it lists every conflicting group (id and name) in the error and makes no changes, rather than silently renaming, merging or deleting anyone's club. Resolve the conflicts by hand (rename one, or decide how to merge two real clubs, given the fan-out into their picks/comments/nominations) and re-run `alembic upgrade head`.

### "Forgot your invite code?"

`GET /groups/lookup?group_name=&member_name=` returns a group's invite code given its name and a member's name (case-insensitive exact match on both). It returns the *same* generic "no matching member found" error whether the group doesn't exist or that name simply isn't a member of it — distinguishing the two would let someone probe which club names are taken.

### Open Library: one fetch helper, two endpoints

`/books/search` and `/books/trending` (the Vote page's default "Popular right now" list) both go through the same private `_fetch()` in `backend/app/services/open_library.py` - same timeout, same User-Agent, same translation of any failure into one `OpenLibraryError` - and the same `_open_library_call()` in the router that turns that into a `502` with a consistent message. Neither route has its own copy of that logic. On the frontend, both render through the same `CandidateRow` list; `Vote.tsx` just picks which query's result to show (`isSearching ? search : trending`) and the rest of the section - loading, error, empty, list - doesn't know or care which one it's looking at. Full write-up in `docs/BUILD_NOTES.md`.

### Highlights: signed direct-to-Cloudinary uploads

Photos never pass through this backend. The flow is: `POST /uploads/signature` signs an upload request (params + a HMAC-SHA1 hash of them, using `CLOUDINARY_API_SECRET`, which never leaves the server) → the browser uploads the file straight to Cloudinary with that signature → Cloudinary hands back a URL, which the browser then sends to `POST /picks/{id}/highlights` to save. `backend/app/services/cloudinary.py` has the signing implementation and the reasoning for each param signed; it was checked against the real `cloudinary` Python SDK's output (installed temporarily, not a dependency) and, once real credentials were available, against a real Cloudinary account end to end (upload, verify, delete) - see `docs/BUILD_NOTES.md`.

Two things worth knowing:

- `POST /picks/{id}/highlights` checks that `image_url` actually starts with `https://res.cloudinary.com/{our cloud name}/` before saving it. This isn't a hard security boundary (the column is still just a string), but it keeps the route from becoming "paste any external image URL into someone's highlights feed" - the whole point of signing uploads is that they went through *our* Cloudinary account.
- Like every other write in this app, the uploader is always the caller (`X-User-Id`), never a client-supplied field - `HighlightCreate` has no `user_id` at all.

### A group can read several books at once; a book leaves once everyone's finished it

There is no "one current pick per group" rule (there used to be, a partial unique index; it's gone). Starting a book (`POST /nominations/{id}/promote`, or `POST /groups/{id}/picks` directly) never touches any other pick, so a club can have as many books going at once as it likes. The Dashboard renders one independent section per current pick - its own cover/info, its own members' progress, your own update form, its own highlights gallery - and Discussion is scoped the same way: `/discussion/:pickId` is one book's thread, and the bare `/discussion` nav link goes straight there when there's exactly one current book, or shows a small chooser when there's more than one.

A pick moves itself from "current" to "past" - there's no group-wide "mark as finished" button anymore. Each member has their own `finished` flag on `MemberProgress` (`PUT /picks/{id}/progress` with `{"finished": true}`); the moment every *current* `GroupMember` of that pick's group has it set, the backend moves that one pick to "past" and stamps its `finished_at`. That check:

- Is scoped to a single `pick_id`, never "the group's" progress - with several current picks possible, each finishes independently (see `_complete_pick_if_everyone_finished` in `backend/app/routers/progress.py`).
- Reads group membership fresh every time, not a snapshot taken when the pick started - a member who joins partway through has to finish it too before it completes, however long ago everyone else did.
- Only ever moves forward. Unfinishing (`{"finished": false}`) after the group has already completed a pick doesn't reopen it.

`PATCH /picks/{id}` can still set a pick's status by hand (kept as a general-purpose edit, and used by the test suite as a fixture shortcut) - the frontend just never calls it for this anymore.

### Editing and deleting: whose identity, and what goes with it

Every "my own X" route (`DELETE /picks/{id}/progress/me`, `DELETE /comments/{id}`, `DELETE /highlights/{id}`) scopes itself to the caller's own row using `user.id` from `CurrentUser` - the `X-User-Id`-header-backed dependency in `backend/app/deps.py` - and nothing else. There is no `user_id` field in any of their request bodies for a client to spoof; ownership is always looked up server-side (`comment.user_id != user.id`, same pattern `DELETE /highlights/{id}` already used), never trusted from what was sent. Every one of these routes has a test asserting a *different, real, authenticated* member gets `403` trying the same call, not just a happy-path test - see `backend/tests/test_edit_and_delete.py`.

Deleting a whole pick (`DELETE /picks/{id}`) and deleting a nomination (`DELETE /nominations/{id}`) are different: any member can call them, matching the app's existing no-ownership spirit (anyone can already promote a nomination or edit a pick's dates) - the frontend's confirmation dialog is the only thing standing between a click and the deletion, so it names the book and spells out what's being removed.

Their cascades work two different ways, both already established elsewhere in this codebase before this round:

- **`DELETE /picks/{id}`** is a single `db.delete(pick)`. `MemberProgress`, `Comment`, and `Highlight` all have `ondelete="CASCADE"` on their foreign key to `book_picks.id` - a **database-level** constraint, not an ORM relationship (`BookPick` declares no `relationship()` to any of them) - so Postgres removes all three tables' rows itself in the same transaction. Confirmed directly against `pg_constraint` on the running database, not just read off the model source, before relying on it.
- **`DELETE /nominations/{id}`** is a single `db.delete(nomination)`. `Nomination.votes` has an **ORM-level** `cascade="all, delete-orphan"` (already relied on by `promote_nomination`, which deletes the winning nomination the same way), so SQLAlchemy issues the `Vote` deletes itself.

Either way, a deleted pick or nomination's highlights leave their underlying Cloudinary images in place - the same accepted trade-off as `DELETE /highlights/{id}` (below), just reached from a different route.

### Additions beyond the original spec

- `POST /nominations/{id}/promote`: turns a nominated book into a current pick and removes it from the ballot, atomically. Without it, voting has no outcome.
- A **Start a new club** option on the join screen, and a **Start reading** button (Vote page). Without them, the only way to get a club started or a book off the ballot would be calling the API by hand.
- A **Settings** page (member-only, reachable from the nav): the group's name, its invite code with a copy button, and the member roster.
- `GET /books/trending`, so the Vote page's nominate section is never empty before anyone searches (above).
- `Comment.author_page_at_post` (above), and a nullable `Book.total_pages`: Open Library often has no page count, so nominating never requires one - the nominate UI offers an optional field for it, and a member's progress shows "Page N · Total pages unknown" instead of a bar for a book without one.
- The database itself enforces "one vote per user per nomination" (composite key), "a book can be on the ballot once", "group names are unique", and "a highlight's page number, if given, is positive" (all above).

## Visual design: "cozy vintage library"

The look and feel is a warm, literary, secondhand-bookshop palette rather than a stark tech-product one. Everything below lives in `frontend/src/index.css` (tokens, texture, motion), `frontend/src/styles.ts` (shared class strings, member colors), and a handful of small decorative components (`Ornament`, `CornerFlourish`, `BookshelfBackdrop`).

**Palette** (each a full 50-900 Tailwind-style ramp; every combination actually used in the app is checked against WCAG AA - see `docs/BUILD_NOTES.md` for the contrast numbers):

| Role | Hex | Tailwind token |
| --- | --- | --- |
| Page background | `#F5EFE1` | `bg-parchment` |
| Card/input surface | `#FBF6EC` | `bg-parchment-card` |
| Primary text | `#2B2420` | `text-ink-900` |
| Muted text | `#6B5A4B` | `text-ink-600` |
| Primary accent (buttons, links, key highlights) | `#7A2E2E` | `bg-burgundy-700` / `text-burgundy-700` |
| Secondary accent (borders, dividers, small accents) | `#B8935A` (light tints/fills) or `#8C6B3D`/`#6E5330` (anything needing real contrast - borders, star glyphs) | `bg-brass-500`, `border-brass-700`, `text-brass-800` |
| Status tags ("currently reading" / "finished") | `#3D5240` | `bg-forest-700` / `text-forest-700` |

Errors and the spoiler-comment badge intentionally stayed plain Tailwind red, not the decorative palette - a warning should read as a warning.

**Type**: headings keep the pre-existing system serif stack (Georgia/Palatino/Iowan Old Style). Body text and UI labels use **Libre Franklin** (Google Fonts, loaded in `index.html`), a warm humanist sans chosen to avoid reading as a default system font.

**Motion**: one shared `appear` animation (fade + 6px slide, 220ms) is baked into every card via `cardClass`, so it applies everywhere automatically; a `page-fade` (200ms) plays on tab switches; an opt-in `card-lift` hover (translateY + deeper shadow, 200ms) is applied to book/member-specific rows only. Everything is wrapped in `prefers-reduced-motion`.

Want to retint something? Change the ramp in `index.css`'s `@theme` block - every component references the named tokens (`burgundy-700`, `forest-100`, etc.), not raw hex, so a palette swap is a one-file change.

## Deploying later (nothing is set up yet)

The project is laid out so hosting is a configuration exercise, and no host-specific files (Dockerfile, `render.yaml`, `vercel.json`, ...) are included. When you choose a host:

**Backend (any host that runs Python and offers Postgres)**
- Install: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Run `alembic upgrade head` as a release/pre-deploy step, not at app start.
- Set `DATABASE_URL` (the host's `postgres://...` URL works as-is), `CORS_ORIGINS` (your frontend's exact origin, with no trailing slash) and `OPEN_LIBRARY_USER_AGENT`.
- `GET /health` is available for health checks.

**Frontend (any static host)**
- Build: `npm ci && npm run build`, publish the `dist/` folder.
- Set `VITE_API_URL` to the deployed backend URL **before** building.
- It is a single-page app with client-side routes, so configure the host to serve `index.html` for unknown paths (a "rewrite to index.html" rule); otherwise refreshing on `/history` will 404.

## Known limitations

- **No real authentication** (see above).
- **Open Library is slow and occasionally times out** (~3 s typical, and I saw a timeout while building this). The search route returns a clean `502` and the UI offers "Try again". Searching runs on submit rather than as you type for the same reason.
- There's still no way to *edit* a posted comment or an already-set page count, only delete/re-post (comments) or fill in a blank once (page count, and only while it's still null - see `PATCH /books/{id}`).
- History loads each past book's ratings with its own request. That's fine for a club; a single "picks with progress" endpoint would be the fix if it ever grew large.
- Deleting a highlight (on its own, or as part of deleting a whole pick) only removes its database row; the underlying Cloudinary asset is left in place (an orphaned image costs nothing and exposes nothing further once nothing references it). Actually removing it would need a second signed call to Cloudinary's *admin* API - a different auth scheme (HTTP Basic, not the upload API's param-signing) - which felt like more moving parts than a club photo gallery needs right now.
