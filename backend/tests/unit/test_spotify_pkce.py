from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from music_taste.services.spotify.pkce import (
    SCOPES,
    authorize_url,
    code_challenge,
    new_code_verifier,
    new_state,
)


def test_code_challenge_matches_rfc7636_appendix_b() -> None:
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"

    assert code_challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_verifier_uses_allowed_characters_and_length() -> None:
    verifier = new_code_verifier()

    assert 43 <= len(verifier) <= 128
    assert re.fullmatch(r"[A-Za-z0-9\-._~]+", verifier)
    assert new_code_verifier() != verifier
    assert new_state() != new_state()


def test_authorize_url_carries_pkce_parameters_and_required_scopes() -> None:
    url = authorize_url(
        client_id="cid", redirect_uri="http://127.0.0.1:8501/", state="st", verifier="v" * 43
    )

    parsed = urlparse(url)
    params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    assert (
        f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        == "https://accounts.spotify.com/authorize"
    )
    assert params == {
        "client_id": "cid",
        "response_type": "code",
        "redirect_uri": "http://127.0.0.1:8501/",
        "code_challenge_method": "S256",
        "code_challenge": code_challenge("v" * 43),
        "state": "st",
        "scope": " ".join(SCOPES),
    }
    assert set(SCOPES) == {
        "user-library-read",
        "user-top-read",
        "user-read-recently-played",
        "playlist-read-private",
        "playlist-read-collaborative",
        "playlist-modify-private",
        "playlist-modify-public",
    }
    assert "client_secret" not in url
