from __future__ import annotations

from music_taste.ui.pages._placeholder import render_placeholder

TITLE = "Taste Analysis"


def render() -> None:
    render_placeholder(
        TITLE,
        [
            "評価分布",
            "アーティスト別・アルバム別の傾向",
            "タグと評価の関係",
            "高評価曲と低評価曲の比較",
            "評価の蓄積による嗜好の変化",
        ],
    )
