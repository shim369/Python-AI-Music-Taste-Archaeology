from __future__ import annotations

from music_taste.ui.pages._placeholder import render_placeholder

TITLE = "Dashboard"


def render() -> None:
    render_placeholder(
        TITLE,
        [
            "登録楽曲数・評価済み楽曲数",
            "評価分布",
            "最近の評価履歴",
            "最近のAI分析結果",
        ],
    )
