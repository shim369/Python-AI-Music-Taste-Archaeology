"""PKCE helpers (RFC 7636, S256)."""

from __future__ import annotations

import base64
import hashlib
import secrets
from urllib.parse import urlencode

AUTHORIZE_URL = "https://accounts.spotify.com/authorize"

# Read-only scopes for importing the user's own library (design §1.3).
SCOPES = ("user-library-read", "user-top-read", "user-read-recently-played")


def new_code_verifier() -> str:
    """64 URL-safe characters (allowed: letters, digits, '-', '_'), within the 43-128 limit."""
    return secrets.token_urlsafe(48)


def code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def new_state() -> str:
    return secrets.token_urlsafe(32)


def authorize_url(*, client_id: str, redirect_uri: str, state: str, verifier: str) -> str:
    params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "code_challenge_method": "S256",
        "code_challenge": code_challenge(verifier),
        "state": state,
        "scope": " ".join(SCOPES),
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"
