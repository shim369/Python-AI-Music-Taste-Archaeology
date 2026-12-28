"""ASGI entry point: `uvicorn music_taste.api.main:app --reload` locally; Vercel in step 5."""

from music_taste.api.app import create_app

app = create_app()
