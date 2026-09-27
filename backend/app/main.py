"""FastAPI application entry point: wires up CORS and mounts each router.

Run locally with:  uvicorn app.main:app --reload
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import auth, books, comments, groups, highlights, nominations, picks, progress, uploads

app = FastAPI(title="Around the Pages API", version="0.1.0")

# The React app is served from a different origin than this API (Vite on :5173 in
# dev, a static host in production), so the browser enforces CORS. The allowed
# origins come from the CORS_ORIGINS env var so deploying is a config change.
#
# allow_credentials=True is what lets the browser attach the httpOnly access_token
# cookie (see app/deps.py, app/routers/auth.py) to a cross-origin request at all -
# without it, fetch() would silently drop the cookie on both the way out (it
# wouldn't be sent) and the way back (a Set-Cookie from login/register would be
# ignored). The frontend's own fetch calls must match with `credentials: "include"`
# (see frontend/src/api/client.ts) - both sides have to opt in, or nothing works.
# CORSMiddleware also refuses to combine allow_credentials=True with a wildcard
# origin (the browser wouldn't honour that combination anyway), which is a second,
# independent reason allow_origins has always had to be an explicit list here, not "*".
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(groups.router)
app.include_router(books.router)
app.include_router(picks.group_router)
app.include_router(picks.router)
app.include_router(progress.router)
app.include_router(comments.pick_router)
app.include_router(comments.router)
app.include_router(nominations.group_router)
app.include_router(nominations.router)
app.include_router(highlights.pick_router)
app.include_router(highlights.router)
app.include_router(uploads.router)


@app.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    """Liveness check for a hosting platform's health probe."""
    return {"status": "ok"}
