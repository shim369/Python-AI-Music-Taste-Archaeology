from __future__ import annotations

from music_taste.ui.pages._placeholder import render_placeholder

TITLE = "Spotify Import"


def render() -> None:
    render_placeholder(
        TITLE,
        [
            "Spotify連携（PKCE）と連携解除",
            "検索して登録",
            "保存済み楽曲・トップ曲・最近再生した曲の取り込み",
        ],
    )
