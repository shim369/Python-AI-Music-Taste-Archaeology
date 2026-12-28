"""Entry point for Vercel (`main:app` in ../vercel.json).

Vercel runs the FastAPI app as one Python function. The package lives under src/,
so put it on the import path before importing the app.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from music_taste.api.main import app

__all__ = ["app"]
