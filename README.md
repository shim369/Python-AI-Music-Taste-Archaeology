# AI Music Taste Archaeology

自分の音楽の好みを、評価とタグとデータ分析で掘り下げる、自分専用の Web アプリです。
聴いた曲に「好き・普通・好きではない」をつけ、タグや月ごとの変化から、どんな曲を好きになりやすいかを確かめます。

## できること

- **集める**: Spotify の保存した曲・よく聴く曲・最近聴いた曲を取り込む。検索や手動でも登録できる
- **評価する**: 1曲ずつ聴きながら、評価（任意で5段階）・主観タグ・コメントをつける
- **聴く**: ホームで「好き」と評価した曲をランダムな順に再生する。再生中はレコードに針が落ちて盤が回る
- **ふりかえる**: ターンテーブルの曲目と、月ごとの盤が並ぶジュークボックスで好みの移り変わりを見る
- **分析する**: 好き率の内訳、月別、タグ、アーティスト、好みの変化
- **プレイリスト**: 星の評価で曲を選んで Spotify に作成し、プレイリストを一覧・再生する
- **管理する**: ライブラリの絞り込みと編集、タグの統合、CSV 出力、Spotify の連携解除

再生には Spotify の埋め込みプレーヤーを使います。

- 自動では鳴りません。再生ボタンを押してください。1曲終わっても次の曲には自動で進みません。
- 全曲を聴けるか試聴になるかは、ブラウザの Spotify のログイン状態などで変わります。
- Spotify の曲 ID がない曲（手動で登録した曲）は再生できません。
- プレイリストの一覧・作成には Spotify の追加権限が必要です。既に連携済みの場合は Spotify 画面から再連携してください。星が未設定の曲や Spotify に紐付いていない曲は作成対象外です。

## 構成

| ディレクトリ | 中身 |
|---|---|
| `web/` | 画面（Next.js）。ターンテーブルのホーム、月ごとのジュークボックス、評価・ライブラリ・タグ・分析・Spotify の画面 |
| `backend/` | API（FastAPI）、DB（SQLAlchemy＋Alembic）、Spotify 連携、ログイン、分析 |
| `docs/` | [デプロイ手順](docs/deploy-vercel.md)、[API 一覧](docs/api.md)、[最初の設計](docs/phase1-design.md) |
| `vercel.json` | Vercel で `web` と `api` を同じドメインに置く設定 |

主な技術は、TypeScript・Next.js・React・three.js（react-three-fiber）・GSAP と、Python・FastAPI・SQLAlchemy です。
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

ブラウザでは `http://localhost:3000` を開きます（開発サーバーは `127.0.0.1:3000` だとログインボタンなどが反応しません）。
データは `backend/data/app.db`（SQLite）に入り、初回にテーブルが作られます。
設定は環境変数か `backend/.env` で変えられます。項目は [backend/.env.example](backend/.env.example) にあります。

## テスト

```sh
cd backend && uv run pytest && uv run ruff check . && uv run mypy src
cd web && npm test && npm run typecheck && npm run build
```

## デプロイ

[docs/deploy-vercel.md](docs/deploy-vercel.md) に、Postgres・Vercel・Spotify で必要な設定をまとめています。
