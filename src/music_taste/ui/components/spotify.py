"""Flash messages and the OAuth redirect handler for the Spotify integration."""

from __future__ import annotations

import streamlit as st

from music_taste.config import Settings
from music_taste.services.spotify.errors import SpotifyError, SpotifyLoginError
from music_taste.services.spotify.factory import open_spotify
from music_taste.ui.bootstrap import open_session

FLASH_KEY = "spotify_flash"


def flash(kind: str, message: str) -> None:
    st.session_state[FLASH_KEY] = (kind, message)


def show_flash() -> None:
    entry = st.session_state.pop(FLASH_KEY, None)
    if entry is None:
        return
    kind, message = entry
    if kind == "success":
        st.success(message, icon=":material/check:")
    else:
        st.error(message, icon=":material/error:")


def handle_oauth_callback(settings: Settings) -> bool:
    """Complete a login when Spotify redirects back with `?code=&state=` (or `?error=`).

    Returns True when the request was a callback; the query string is always cleared
    so the one-time code does not linger in the address bar or browser history.
    """
    params = st.query_params
    state = params.get("state")
    code = params.get("code")
    error = params.get("error")
    if state is None or (code is None and error is None):
        return False
    st.query_params.clear()

    try:
        if error is not None or code is None:
            raise SpotifyLoginError(
                "Spotify でのログインがキャンセルされました。"
                if error == "access_denied"
                else "Spotify でのログインに失敗しました。"
            )
        with open_session() as session, open_spotify(settings, session) as spotify:
            spotify.auth.complete_login(session, code=code, state=state)
        _remember_account(settings)
    except SpotifyError as exc:
        flash("error", str(exc))
    else:
        flash("success", "Spotify に接続しました。")
    return True


def _remember_account(settings: Settings) -> None:
    """Best effort: the login already succeeded even if GET /me fails."""
    try:
        with open_session() as session, open_spotify(settings, session) as spotify:
            user = spotify.client.me()
            spotify.auth.remember_display_name(user.display_name or user.id)
    except SpotifyError:
        pass
