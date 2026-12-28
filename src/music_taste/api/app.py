"""FastAPI application for the web frontend (deployed as a Vercel Python function).

Routes other than `/api/health` and `/api/auth/login` require a signed-in session;
new routers are included with `dependencies=[Depends(require_login)]`.
"""

from __future__ import annotations

from fastapi import FastAPI

from music_taste.api import auth


def create_app() -> FastAPI:
    app = FastAPI(title="Music Taste", docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(auth.router)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
