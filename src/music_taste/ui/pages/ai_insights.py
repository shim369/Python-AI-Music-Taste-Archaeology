from __future__ import annotations

from music_taste.ui.pages._placeholder import render_placeholder

TITLE = "AI Insights"


def render() -> None:
    render_placeholder(
        TITLE,
        [
            "Geminiに送るデータのプレビュー",
            "嗜好の仮説と、支持・反証データ",
            "次に評価すべき曲の条件",
        ],
    )
