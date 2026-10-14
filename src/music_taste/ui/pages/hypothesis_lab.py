from __future__ import annotations

from music_taste.ui.pages._placeholder import render_placeholder

TITLE = "Hypothesis Lab"


def render() -> None:
    render_placeholder(
        TITLE,
        [
            "仮説の一覧と詳細",
            "自分で仮説を登録",
            "関連する楽曲の評価と再分析",
            "検証結果（支持・不支持・保留）",
        ],
    )
