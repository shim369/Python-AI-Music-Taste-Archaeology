from __future__ import annotations

from music_taste.ui.pages._placeholder import render_placeholder

TITLE = "Music Library"


def render() -> None:
    render_placeholder(
        TITLE,
        [
            "楽曲一覧と検索・絞り込み",
            "評価キュー（未評価曲を順に評価）",
            "評価・タグの登録と編集",
            "手動登録（Spotifyにない曲）",
        ],
    )
