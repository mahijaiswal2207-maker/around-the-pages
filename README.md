# Around the Pages

A full-stack book club platform that helps members manage their reading, track progress, discuss books, and decide what to read next.

### ✨ Features

- **Multiple Books & Reading Progress:** Track multiple books simultaneously and see how far each member has read.
- **Spoiler-Safe Discussions:** Discuss books without revealing content to members who haven't reached that point.
- **Quotes & Highlights:** Share photos of memorable quotes and passages.
- **Reading History & Ratings:** Explore previously completed books and members' ratings.
- **Book Nominations & Voting:** Nominate books and vote on the club's next read.
- **User Authentication:** Email and password-based accounts with self-service password recovery.

### 🛠️ Tech Stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, Vite, TypeScript, Tailwind CSS 4, TanStack Query |
| Backend | FastAPI, SQLAlchemy 2, Alembic |
| Database | PostgreSQL |

### 🔐 Authentication & Email

The application supports email and password authentication, with security-question-based password recovery. Email verification and email-based password resets are also implemented but disabled by default, so no email service is required to run the application locally.

See [Email Features](https://github.com/mahijaiswal2207-maker/around-the-pages#email-features-on-or-off) and [Password Recovery](https://github.com/mahijaiswal2207-maker/around-the-pages#password-recovery-security-question-vs-emailed-link) for details.

---

## Repository layout

```
backend/
  app/
    main.py            App entry point: CORS + mounting routers
    config.py          Settings from environment variables
    database.py        Engine, session, declarative Base
    models.py          SQLAlchemy models (the database shape)
    deps.py            Shared dependencies: "who is calling", "are they in this group"
    security.py        Password hashing, JWTs, random tokens (registration/reset links)
    schemas/           Pydantic models (the API shape), one file per area
    routers/           One router per area: auth, groups, books, picks, progress, comments, nominations, highlights, uploads
    services/          Open Library client, Cloudinary upload signing, Resend email sending
  alembic/             Migrations (env.py reads the app's settings)
  tests/               pytest suite (runs against a real Postgres)
frontend/
  src/
    api/               fetch wrapper, TypeScript types, TanStack Query hooks
    pages/             Register, Login, VerifyEmail, ForgotPassword, ForgotPasswordEmail, ResetPassword, JoinClub,
                        Dashboard, Discussion, History, Vote, Settings
    components/        Layout, route guards (RequireAuth, RequireGroup), and shared UI pieces
    AuthProvider.tsx   "Am I signed in" - wraps GET /auth/me
    GroupProvider.tsx  "Which club is active right now" - a per-browser preference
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
| `SECRET_KEY` | yes in production | a dev-only placeholder | Signs every session's JWT (see `app/security.py`). The placeholder is fine on a laptop only you can reach; generate a real one before deploying (`openssl rand -hex 32`) - anyone who has this value can forge a valid session cookie for any account. |
| `JWT_EXPIRY_DAYS` | no | `7` | How long a signed-in session lasts before it has to sign in again. |
| `ENVIRONMENT` | yes in production | `development` | `development` or `production`. Picks the session cookie's `SameSite`/`Secure` pairing - `Lax`/not-`Secure` in development (frontend and backend share `localhost` as a site), `None`/`Secure` in production (a frontend and backend on genuinely different domains, e.g. Vercel + Render, are cross-*site* - a browser never sends a `Lax` cookie on that fetch/XHR at all). See [the cookie/CORS design notes](#cookies-cors-and-samesite) below. |
| `EMAIL_FEATURES_ENABLED` | no | `false` | Master switch for email verification at sign-up and emailed password resets. Off: accounts work immediately, and a forgotten password is self-reset with the security question set at sign-up (or, for an account old enough to predate that feature, by an admin script). On: the full email flow, plus the security question still works as an alternative. See [Email features](#email-features-on-or-off) and [Password recovery](#password-recovery-security-question-vs-emailed-link). |
| `RESEND_API_KEY`, `FROM_EMAIL` | only if email features are on | blank | From a (free) [Resend](https://resend.com) account. Sends verification and password-reset emails. Ignored while the flag is off. Left blank with the flag on, `app/services/email.py` logs the email (link included) instead of sending it. |
| `FRONTEND_URL` | only if email features are on | `http://localhost:5173` | Where the frontend lives, for building the links this backend emails out (verify-email, reset-password). Ignored while the flag is off. Not the same thing as `CORS_ORIGINS`, which is about which origins may *call* this API. |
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
# .env.example leaves SECRET_KEY commented out; a safe dev-only default fills
# in as long as it stays that way. For anything beyond your own laptop,
# generate a real one and uncomment it in .env:
python3 -c "import secrets; print(secrets.token_hex(32))"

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

Open the frontend and **create an account** (email + password typed twice + display name + a security question and answer, picked from a short fixed list). With email features off, the default, you're signed straight in - no email involved. With them on (`EMAIL_FEATURES_ENABLED=true`) and no `RESEND_API_KEY`/`FROM_EMAIL`, the verification email is logged to the backend's console instead of sent, link included; copy that link into the browser to verify. Then **start a new club**. Your invite code appears at the top of every page (click it to copy) and on the Settings page. Friends create their own accounts and use the code to join.

Forgot your password? Click **"Forgot password?"** on the login page - it's there whether email features are on or off - and answer your security question to set a new one, no email required. See [Password recovery](#password-recovery-security-question-vs-emailed-link).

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

Interactive documentation is served at `/docs` when the backend is running. All routes except those marked *public* require a valid session cookie (set by `POST /auth/login`; the browser sends it automatically) and only expose data for groups the caller belongs to.

| Area | Routes |
| --- | --- |
| Auth | `GET /auth/config` (*public*, whether email features are on, plus the fixed list of security questions), `POST /auth/register` (*public*), `POST /auth/login` (*public*, sets the session cookie), `POST /auth/logout`, `GET /auth/me`; `POST /auth/forgot-password/lookup` and `POST /auth/forgot-password/reset` (*public*, security-question recovery - always available, regardless of the flag); and, **only with email features on** (otherwise `404`): `POST /auth/verify-email`, `POST /auth/resend-verification`, `POST /auth/forgot-password`, `POST /auth/reset-password` (all *public*) |
| Groups | `POST /groups` (creates and joins the caller as its first member), `GET /groups/mine` (every club the caller belongs to), `GET /groups/{invite_code}` (look up before joining), `POST /groups/{invite_code}/join` (idempotent), `GET /groups/{group_id}/members` |
| Books | `GET /books/search?q=`, `GET /books/trending?limit=` (Open Library's "trending today", every book with a page count, cached for an hour - see below), `POST /books`, `GET /books/{id}`, `PATCH /books/{id}` (fill in a missing page count; 409 if already set) |
| Picks | `POST /groups/{group_id}/picks`, `GET /groups/{group_id}/picks?status=`, `GET /picks/{id}`, `PATCH /picks/{id}`, `DELETE /picks/{id}` (any member; cascades to its progress/comments/highlights) |
| Progress | `GET /picks/{id}/progress`, `PUT /picks/{id}/progress`, `DELETE /picks/{id}/progress/me` (own only) |
| Comments | `POST /picks/{id}/comments`, `GET /picks/{id}/comments`, `GET /comments/{id}` (reveal), `DELETE /comments/{id}` (own only) |
| Nominations | `POST /groups/{group_id}/nominations`, `GET /groups/{group_id}/nominations`, `PUT` / `DELETE /nominations/{id}/vote`, `POST /nominations/{id}/promote`, `DELETE /nominations/{id}` (withdraw; any member) |
| Highlights | `POST /picks/{id}/highlights`, `GET /picks/{id}/highlights`, `DELETE /highlights/{id}` (own only) |
| Uploads | `POST /uploads/signature` (signs a direct-to-Cloudinary upload; see below) |
| Meta | `GET /health` |

## Design decisions worth knowing

### How identity works (real accounts)

Real accounts: email + password. `POST /auth/register` creates an account (see [Email features](#email-features-on-or-off) for whether it must be verified first); `POST /auth/login` checks the password and sets an **httpOnly, Secure** session cookie carrying a signed JWT. The browser never touches the token itself - it just gets sent back automatically on every request to this API. `GET /auth/me` returns whoever that cookie names, and every other router derives "who is calling" the exact same way, through one shared dependency: `backend/app/deps.py`'s `get_current_user`. That was already true before real accounts existed (it read an `X-User-Id` header instead of a cookie) - only *how* identity is established changed; the rule that every route depends on that one function, never on anything a request body claims about itself, didn't.

A signed-in account can belong to several clubs. Joining one is still `POST /groups/{invite_code}/join` - no body needed anymore, the account comes from the cookie - and it's idempotent: joining a club you're already in just returns it, no error. `GET /groups/mine` lists every club an account belongs to, which is what the frontend's post-login "choose your club" gate (`JoinClub.tsx`) uses to skip straight to a solo club's Dashboard, or offer a switcher for more than one. The previous round's password-less "forgot your invite code?" lookup (by club name + member name) is gone - `GET /groups/mine` makes it unnecessary, and it only ever existed to work around not having real accounts to list against in the first place.

Backend routes that used to trust a client-sent identity (there weren't any that trusted a *body* field even in the password-less version - see the [ownership writeup](#editing-and-deleting-whose-identity-and-what-goes-with-it) below) needed zero changes beyond `get_current_user` itself: `MemberPick`/`MemberGroup`/`MemberNomination` and every router built on `CurrentUser` were already written against "whoever `get_current_user` resolves," so swapping what that function reads from - a header, then a cookie - is the entire migration for all of them.

#### Email features: on or off

`EMAIL_FEATURES_ENABLED` (default **`false`**) is one switch for everything that needs an email service: verifying an address when someone signs up, and resetting a forgotten password by emailed link. Off by default so the app runs with no email provider and no domain. None of the email code was removed - the token tables, `services/email.py`, and every route are still there.

| | **Off** (default) | **On** |
| --- | --- | --- |
| `POST /auth/register` | account is created already verified, nothing sent, and the response says `verification_required: false` | account starts unverified; a verification link is emailed (or logged, with no Resend configured) |
| `POST /auth/login` | never looks at `email_verified` | rejects an unverified account (after the password matches) |
| verify-email, resend-verification, forgot-password, reset-password | `404` "Email features are turned off on this server." (checked before the request body, so the answer is the same whatever was sent) | work as documented |
| `GET /auth/config` | `{"email_features_enabled": false}` | `{"email_features_enabled": true}` |
| Frontend | sign-up signs you straight in (or lands on `/login` with "Account created, please log in." if that sign-in fails); no "Forgot password?" link; the verify/forgot/reset pages say email is turned off | "Check your inbox" screen, "Forgot password?", and the three pages as before |
| `RESEND_API_KEY`, `FROM_EMAIL`, `FRONTEND_URL` | not read, not required | used to send/build the emails |

The frontend reads the flag from `GET /auth/config` rather than hardcoding it, and decides what to do after sign-up from the register response itself (`verification_required`), so it can't disagree with what the server actually did.

**The admin fallback.** For an account that has neither a working security question (see [Password recovery](#password-recovery-security-question-vs-emailed-link) below) nor email features to fall back on, resetting its password is an admin job, run from `backend/` against whatever database `DATABASE_URL` points at:

```bash
python -m scripts.reset_password someone@example.com            # prompts twice, no echo (recommended)
python -m scripts.reset_password someone@example.com 'new-password'
```

It hashes with the app's own `hash_password`, applies the app's own rules (email trimmed and lowercased; password 8-72 characters), and updates an existing account only - it never creates one. Exit status is `0` updated, `1` no account with that email, `2` invalid input. Giving the password as an argument leaves it in your shell history; omit it to be prompted. It doesn't sign anyone out (sessions are stateless JWTs with nothing to revoke - the same limitation as an emailed reset).

**Turning email features back on.** Set `EMAIL_FEATURES_ENABLED=true`, plus `RESEND_API_KEY` and `FROM_EMAIL` from a Resend account (with a verified sending domain, unless you're only testing to your own address) and `FRONTEND_URL` set to the frontend's real origin, then restart the backend. Nothing else changes and no migration is needed. Accounts created while it was off are already marked verified, so nobody is locked out - but note that they were never *actually* verified: turning the flag on does not go back and check that their addresses are real.

**Email addresses** are trimmed and lowercased in one place (`NormalizedEmail` in `backend/app/schemas/auth.py`, used by register, login, resend, forgot, and the script), so `Me@X.com` and `me@x.com` are one account and the database only ever holds the lowercase form. Format checking is `EmailStr` (the `email-validator` library) plus a rule against one-letter top-level domains, which it lets through. With email off, that is *all* the validation there is: an address that's well-formed but not real is accepted, since nothing ever emails it.

#### Password recovery: security question vs. emailed link

Two self-service recovery paths coexist, plus the admin script above as the last resort:

| | Security question | Emailed link |
| --- | --- | --- |
| Available | always, regardless of `EMAIL_FEATURES_ENABLED` | only with `EMAIL_FEATURES_ENABLED=true` |
| Set up | at registration - one of four fixed questions, plus an answer | nothing to set up |
| How it works | `POST /auth/forgot-password/lookup` (email → the account's question) then `POST /auth/forgot-password/reset` (email + answer + new password) | `POST /auth/forgot-password` (emails/logs a one-time link) then `POST /auth/reset-password` (token + new password) |
| Reusable | yes - the same question/answer work again next time | no - one-time token |
| Frontend | `/forgot-password`, linked unconditionally from the login page | `/forgot-password/email`, only reachable (and only linked) with the flag on |

The answer is normalised the same way email is (trimmed, lowercased) before hashing with the app's own password hasher - `Fluffy`, `fluffy`, and ` FLUFFY ` are the same answer, and none of them are stored in plain text.

**The lookup route's privacy trade-off, stated explicitly:** `POST /auth/forgot-password/lookup` answers `404` for an unregistered email and a different, specific `409` ("this account doesn't have a security question set up... ask whoever runs this club's server") for one that predates this feature - which means the route confirms whether an email is registered on this server at all, something the rest of this app deliberately avoids (login's single generic 401, and the emailed-link route's identical response either way). For a private, invite-only book club, knowing "is this even an account here" in exchange for genuine self-service recovery is judged an acceptable trade; it would not be for a public-facing service. The second route, `POST /auth/forgot-password/reset`, draws the line back the other way and answers with exactly one generic message ("That answer didn't match. Nothing was changed.") whether the email is unknown, has no question set, or the answer is wrong - it never becomes a second way to probe either fact.

**Accounts created before this feature existed** have no security question at all (nothing to derive one from - see the migration in `docs/BUILD_NOTES.md`). They'll get the `409` fallback message pointing at the admin, and need `scripts/reset_password.py` run for them once, same as any account with email features off and no question set for any other reason.

#### Cookies, CORS, and SameSite

The frontend and backend are different *origins* even in local dev (`localhost:5173` vs `localhost:8000` - different ports), so three things all have to agree for the cookie to actually work:

1. **The cookie's own flags** (`backend/app/routers/auth.py`'s `_set_auth_cookie`): `httponly` (JavaScript can never read it - the frontend doesn't need to, and an XSS bug shouldn't be able to steal a session by reading `document.cookie`), and `secure`/`samesite`, paired together off one setting (see below).
2. **CORS, server side** (`backend/app/main.py`): `allow_credentials=True` on `CORSMiddleware`, and `allow_origins` set to `CORS_ORIGINS`'s parsed list, naming the frontend's exact origin(s) - never a wildcard `"*"`, which is both refused outright once credentials are allowed (the browser wouldn't honour that combination anyway) and simply not what `CORS_ORIGINS`'s default or any real deployment value here is.
3. **The fetch call, client side** (`frontend/src/api/client.ts`): every request passes `credentials: "include"`, or the browser won't attach the cookie on the way out, or accept a new one on the way back, regardless of what the server sends.

**`SameSite`/`Secure`** are the two most likely to need revisiting between environments, so they're paired off one setting (`ENVIRONMENT`, default `development`) rather than hardcoded or set independently - browsers reject `SameSite=None` without `Secure`, so letting the two drift apart is a way to misconfigure this into "works in no browser" by mistake. The browser's notion of "site" for this purpose is the *registrable domain*, ignoring port and scheme - `localhost:5173` and `localhost:8000` are different *origins* but the same *site*, so a `Lax` cookie is sent on fetch requests between them just fine (`Lax` blocks cross-*site* requests, not merely cross-origin ones on the same site) - which is what `ENVIRONMENT=development` (the default) sets, along with leaving `Secure` off (nothing to protect on a laptop only you can reach). A frontend and backend that happen to share a registrable domain in production too (e.g. `app.example.com` and `api.example.com`, both `example.com`) could in principle keep using `Lax`, but this app doesn't special-case that - `ENVIRONMENT=production` always sets `None`+`Secure`, which still works whether or not the two sites turn out to be related, at the cost of not using `Lax`'s slightly tighter semantics in that one case. Where it actually matters is two genuinely unrelated domains (say, a frontend on Vercel's own domain and a backend on Render's) - a real cross-*site* setup, where a browser refuses to send a `Lax` cookie on a fetch/XHR at all, and only `None` (which in turn *requires* `Secure` - true in production, over real HTTPS) is ever sent. `Secure`-over-`http://localhost` was also confirmed directly to work in development regardless, because of a browser-level exception treating `localhost` as a trustworthy origin even without the flag mattering either way - see `docs/BUILD_NOTES.md`.

### Spoiler gating

A comment marked as a spoiler is hidden from a viewer when **the viewer's current page is behind the author's page at the time the comment was posted** (authors always see their own). The full reasoning is in `backend/app/routers/comments.py`. In brief:

- The author's page is **snapshotted onto the comment when it is posted** (`comments.author_page_at_post`). That column is an addition to the data model you specified, which had no way to know "the author's page at time of posting".
- A gated comment **stays in the list** with `is_gated: true` but **its text is withheld by the server** (`content: null`), so nothing is hidden by CSS alone. "Reveal anyway" is a separate request, `GET /comments/{id}`.
- Someone with no progress counts as page 0, and a spoiler posted at page 0 hides nothing from anyone. The comment box warns about this.

### Group names are unique, and what that means for existing data

`groups.name` is unique, case-insensitively (`Page Turners` and `page turners` collide), enforced by a functional index (`uq_groups_name_lower` on `lower(name)`), not just an application-level check — two people submitting the same name at the same moment still can't both succeed. That uniqueness originally existed to make a name-based "forgot your invite code?" lookup safe (removed this round - see [How identity works](#how-identity-works-real-accounts): `GET /groups/mine` replaced it, since a signed-in account can just list its own clubs directly). It's left in place anyway - two unrelated clubs sharing an exact name is still a confusing coincidence worth avoiding even without that original reason, and there was no request to remove it.

Migration `0002` adds that index. If it's ever run against a database that already has duplicate group names, **it refuses to run**: it lists every conflicting group (id and name) in the error and makes no changes, rather than silently renaming, merging or deleting anyone's club. Resolve the conflicts by hand (rename one, or decide how to merge two real clubs, given the fan-out into their picks/comments/nominations) and re-run `alembic upgrade head`.

### Open Library: one fetch helper, two endpoints

`/books/search` and `/books/trending` (the Vote page's default "Popular right now" list) both go through the same private `_fetch()` in `backend/app/services/open_library.py` - same timeout, same User-Agent, same translation of any failure into one `OpenLibraryError` - and the same `_open_library_call()` in the router that turns that into a `502` with a consistent message. Neither route has its own copy of that logic. On the frontend, both render through the same `CandidateRow` list; `Vote.tsx` just picks which query's result to show (`isSearching ? search : trending`) and the rest of the section - loading, error, empty, list - doesn't know or care which one it's looking at. Full write-up in `docs/BUILD_NOTES.md`.

**Trending books always have a page count.** Open Library's trending endpoint returns no page counts at all, so `open_library.trending()` fetches 30 candidates and looks each one up (the same `number_of_pages_median` field search reads, by work key), 5 at a time with a short per-request timeout. Any book still without a count is dropped, and the default response is the first 15 survivors. The finished list is cached in memory for an hour: a request inside that window makes no Open Library calls at all, and simultaneous requests on a cold cache share one rebuild rather than each starting their own. A lookup that *fails* (as opposed to Open Library answering "no page count") drops that book from the response but stops the list being cached, so one slow request can't leave a book missing for an hour; if every lookup fails it's a `502`, not an empty list. The Vote page's trending cards therefore never ask for a page count, and nominating one is a single click; search results are not filtered, and only the ones lacking a count show a "Total pages" field.

### Highlights: signed direct-to-Cloudinary uploads

Photos never pass through this backend. The flow is: `POST /uploads/signature` signs an upload request (params + a HMAC-SHA1 hash of them, using `CLOUDINARY_API_SECRET`, which never leaves the server) → the browser uploads the file straight to Cloudinary with that signature → Cloudinary hands back a URL, which the browser then sends to `POST /picks/{id}/highlights` to save. `backend/app/services/cloudinary.py` has the signing implementation and the reasoning for each param signed; it was checked against the real `cloudinary` Python SDK's output (installed temporarily, not a dependency) and, once real credentials were available, against a real Cloudinary account end to end (upload, verify, delete) - see `docs/BUILD_NOTES.md`.

Two things worth knowing:

- `POST /picks/{id}/highlights` checks that `image_url` actually starts with `https://res.cloudinary.com/{our cloud name}/` before saving it. This isn't a hard security boundary (the column is still just a string), but it keeps the route from becoming "paste any external image URL into someone's highlights feed" - the whole point of signing uploads is that they went through *our* Cloudinary account.
- Like every other write in this app, the uploader is always the caller (`CurrentUser`, from the session cookie), never a client-supplied field - `HighlightCreate` has no `user_id` at all.

### A group can read several books at once; a book leaves once everyone's finished it

There is no "one current pick per group" rule (there used to be, a partial unique index; it's gone). Starting a book (`POST /nominations/{id}/promote`, or `POST /groups/{id}/picks` directly) never touches any other pick, so a club can have as many books going at once as it likes. The Dashboard renders one independent section per current pick - its own cover/info, its own members' progress, your own update form, its own highlights gallery - and Discussion is scoped the same way: `/discussion/:pickId` is one book's thread, and the bare `/discussion` nav link goes straight there when there's exactly one current book, or shows a small chooser when there's more than one.

A pick moves itself from "current" to "past" - there's no group-wide "mark as finished" button anymore. Each member has their own `finished` flag on `MemberProgress` (`PUT /picks/{id}/progress` with `{"finished": true}`); the moment every *current* `GroupMember` of that pick's group has it set, the backend moves that one pick to "past" and stamps its `finished_at`. That check:

- Is scoped to a single `pick_id`, never "the group's" progress - with several current picks possible, each finishes independently (see `_complete_pick_if_everyone_finished` in `backend/app/routers/progress.py`).
- Reads group membership fresh every time, not a snapshot taken when the pick started - a member who joins partway through has to finish it too before it completes, however long ago everyone else did.
- Only ever moves forward. Unfinishing (`{"finished": false}`) after the group has already completed a pick doesn't reopen it.

`PATCH /picks/{id}` can still set a pick's status by hand (kept as a general-purpose edit, and used by the test suite as a fixture shortcut) - the frontend just never calls it for this anymore.

### Editing and deleting: whose identity, and what goes with it

Every "my own X" route (`DELETE /picks/{id}/progress/me`, `DELETE /comments/{id}`, `DELETE /highlights/{id}`) scopes itself to the caller's own row using `user.id` from `CurrentUser` - the session-cookie-backed dependency in `backend/app/deps.py` - and nothing else. There is no `user_id` field in any of their request bodies for a client to spoof; ownership is always looked up server-side (`comment.user_id != user.id`, same pattern `DELETE /highlights/{id}` already used), never trusted from what was sent. Every one of these routes has a test asserting a *different, real, authenticated* member gets `403` trying the same call, not just a happy-path test - see `backend/tests/test_edit_and_delete.py`.

Deleting a whole pick (`DELETE /picks/{id}`) and deleting a nomination (`DELETE /nominations/{id}`) are different: any member can call them, matching the app's existing no-ownership spirit (anyone can already promote a nomination or edit a pick's dates) - the frontend's confirmation dialog is the only thing standing between a click and the deletion, so it names the book and spells out what's being removed.

Their cascades work two different ways, both already established elsewhere in this codebase before this round:

- **`DELETE /picks/{id}`** is a single `db.delete(pick)`. `MemberProgress`, `Comment`, and `Highlight` all have `ondelete="CASCADE"` on their foreign key to `book_picks.id` - a **database-level** constraint, not an ORM relationship (`BookPick` declares no `relationship()` to any of them) - so Postgres removes all three tables' rows itself in the same transaction. Confirmed directly against `pg_constraint` on the running database, not just read off the model source, before relying on it.
- **`DELETE /nominations/{id}`** is a single `db.delete(nomination)`. `Nomination.votes` has an **ORM-level** `cascade="all, delete-orphan"` (already relied on by `promote_nomination`, which deletes the winning nomination the same way), so SQLAlchemy issues the `Vote` deletes itself.

Either way, a deleted pick or nomination's highlights leave their underlying Cloudinary images in place - the same accepted trade-off as `DELETE /highlights/{id}` (below), just reached from a different route.

### Additions beyond the original spec

- `POST /nominations/{id}/promote`: turns a nominated book into a current pick and removes it from the ballot, atomically. Without it, voting has no outcome.
- A **Start a new club** option on the post-login club picker, and a **Start reading** button (Vote page). Without them, the only way to get a club started or a book off the ballot would be calling the API by hand.
- A **Settings** page (member-only, reachable from the nav): the group's name, its invite code with a copy button, the member roster, and (new this round) a switcher across every club the signed-in account belongs to.
- `GET /books/trending`, so the Vote page's nominate section is never empty before anyone searches (above).
- `Comment.author_page_at_post` (above), and a nullable `Book.total_pages`: Open Library often has no page count, so nominating never requires one - the nominate UI offers an optional field for it, and a member's progress shows "Page N · Total pages unknown" instead of a bar for a book without one.
- The database itself enforces "one vote per user per nomination" (composite key), "a book can be on the ballot once", "group names are unique", "a highlight's page number, if given, is positive", and "one account per email" (all above).
- A one-click **"Resend verification email"** button, inline wherever an unverified account would otherwise be stuck (a fresh registration, or a login attempt on one) - the task asked for the route; wiring a visible way to actually reach it from both places it's needed felt like part of shipping the feature, not an extra.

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
- Set a real `SECRET_KEY` (`openssl rand -hex 32`) - the dev-only placeholder in `app/config.py` is not safe once anyone but you can reach this server.
- Email features stay off unless you set `EMAIL_FEATURES_ENABLED=true`. To use them, also set `RESEND_API_KEY`/`FROM_EMAIL` (a real Resend account)
- Set `ENVIRONMENT=production` - this is what makes the session cookie `SameSite=None; Secure` instead of the dev default `Lax`, required the moment the frontend and backend are on different domains (see [Cookies, CORS, and SameSite](#cookies-cors-and-samesite)).
- `GET /health` is available for health checks.

**Frontend (any static host)**
- Build: `npm ci && npm run build`, publish the `dist/` folder.
- Set `VITE_API_URL` to the deployed backend URL **before** building.
- It is a single-page app with client-side routes, so configure the host to serve `index.html` for unknown paths (a "rewrite to index.html" rule); otherwise refreshing on `/history` will 404.

## Known limitations

- **JWTs can't be revoked before they expire.** Resetting a password (or, in principle, any other "kick this session out" action) changes `hashed_password`, but a session cookie issued *before* that reset is still a validly-signed, unexpired JWT - nothing server-side tracks which tokens have been issued to invalidate them early. Mitigated by keeping `JWT_EXPIRY_DAYS` short (7, by default) rather than by any actual revocation; a real fix would be a server-side session/token-version table, which is real added infrastructure this app doesn't otherwise need.
- **No rate limiting** on `/auth/login`, `/auth/register`, or `/auth/forgot-password`. A private club's login page isn't a realistic target, but there's nothing here stopping a scripted flood of attempts, account-creation spam, or reset-email spam beyond what a hosting platform might add in front of it.
- **With email features off, nothing proves anyone owns the address they signed up with.** That's the price of needing no email service; turning the flag on restores verification for new sign-ups (not retroactively). Self-service password reset itself is *not* limited to email being on any more - see [Password recovery](#password-recovery-security-question-vs-emailed-link) - but it only covers accounts that have a security question set: one predating that feature, or one whose owner can no longer answer their own question, still needs an admin running `scripts/reset_password.py`. The security-question lookup route also confirms whether an email is registered on this server at all, a deliberate trade-off for a private club explained in the same section.
- **No way to change your email or delete your account.** Password reset exists; account-management beyond that doesn't yet.
- **The first Vote-page load after the trending cache expires is slow (~9-10s).** That's 30 page-count lookups, which the hourly cache then hides from everyone else. Two ways to shrink it if it bothers anyone: one batched `key:(A OR B ...)` query instead of 30 (measured at ~1.3s for all 30), or warming the cache on server start. The cache is also per-process and in-memory, so a restart empties it, and a host running several workers rebuilds it once per worker.
- **Open Library is slow and occasionally times out** (~3 s typical, and I saw a timeout while building this). The search route returns a clean `502` and the UI offers "Try again". Searching runs on submit rather than as you type for the same reason.
- There's still no way to *edit* a posted comment or an already-set page count, only delete/re-post (comments) or fill in a blank once (page count, and only while it's still null - see `PATCH /books/{id}`).
- History loads each past book's ratings with its own request. That's fine for a club; a single "picks with progress" endpoint would be the fix if it ever grew large.
- Deleting a highlight (on its own, or as part of deleting a whole pick) only removes its database row; the underlying Cloudinary asset is left in place (an orphaned image costs nothing and exposes nothing further once nothing references it). Actually removing it would need a second signed call to Cloudinary's *admin* API - a different auth scheme (HTTP Basic, not the upload API's param-signing) - which felt like more moving parts than a club photo gallery needs right now.
