"""FastAPI application entry point: wires up CORS and mounts each router.

Run locally with:  uvicorn app.main:app --reload
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import books, comments, groups, highlights, nominations, picks, progress, uploads

app = FastAPI(title="Around the Pages API", version="0.1.0")

# The React app is served from a different origin than this API (Vite on :5173 in
# dev, a static host in production), so the browser enforces CORS. The allowed
# origins come from the CORS_ORIGINS env var so deploying is a config change.
# X-User-Id is a custom header, so it has to be allow-listed explicitly.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
