# AI Music Taste Archaeology

自分の音楽の好みを、評価とタグとデータ分析で掘り下げるアプリです。
聴いた曲に「好き・普通・苦手」をつけ、タグや月ごとの変化から、どんな曲を好きになりやすいかを確かめます。

## 構成

| ディレクトリ | 中身 |
|---|---|
| `web/` | 画面（Next.js）。ターンテーブルのホーム、月ごとのジュークボックス、評価・ライブラリ・タグ・分析・Spotify の画面 |
| `backend/` | API（FastAPI）、DB（SQLAlchemy＋Alembic）、Spotify 連携、ログイン、分析 |
| `docs/` | [デプロイ手順](docs/deploy-vercel.md)、[API 一覧](docs/api.md)、[最初の設計](docs/phase1-design.md) |
| `vercel.json` | Vercel で `web` と `api` を同じドメインに置く設定 |

本番は Vercel（Next.js と Python の関数）と Postgres で動きます。手元では SQLite でも動きます。

## ローカルで動かす

必要なもの: Python 3.12 以上と [uv](https://docs.astral.sh/uv/)、Node.js。

```sh
# API（backend/ で）
cd backend
uv sync
MUSIC_TASTE_LOGIN_USERNAME=shim \
MUSIC_TASTE_LOGIN_PASSWORD_HASH="$(uv run music-taste hash-password)" \
MUSIC_TASTE_COOKIE_SECURE=false \
uv run uvicorn music_taste.api.main:app --port 8000

# 画面（別のターミナルで web/ から）
cd web
npm install
npm run dev   # http://localhost:3000
```

データは `backend/data/app.db`（SQLite）に入り、初回にテーブルが作られます。
設定は環境変数か `backend/.env` で変えられます。項目は [backend/.env.example](backend/.env.example) にあります。

## テスト

```sh
cd backend && uv run pytest && uv run ruff check . && uv run mypy src
cd web && npm test && npm run typecheck && npm run build
```

## デプロイ

[docs/deploy-vercel.md](docs/deploy-vercel.md) に、Postgres・Vercel・Spotify で必要な設定をまとめています。
