"""FastAPI application for the web frontend (deployed as a Vercel Python function).

Routes other than `/api/health` and `/api/auth/login` require a signed-in session:
every other router declares `dependencies=[Depends(require_login)]`.
"""

from __future__ import annotations

from fastapi import FastAPI

from music_taste.api import (
    analysis,
    auth,
    daily,
    hypotheses,
    library,
    next,
    spotify,
    strata,
    tagging,
)
from music_taste.api.errors import install_error_handlers


def create_app() -> FastAPI:
    app = FastAPI(title="Music Taste", docs_url=None, redoc_url=None, openapi_url=None)
    install_error_handlers(app)
    app.include_router(auth.router)
    # Each of these routers requires a signed-in session.
    app.include_router(daily.router)
    app.include_router(library.router)
    app.include_router(analysis.router)
    app.include_router(hypotheses.router)
    app.include_router(next.router)
    app.include_router(spotify.router)
    app.include_router(strata.router)
    app.include_router(tagging.router)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
