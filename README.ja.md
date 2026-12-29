# AI Music Taste Archaeology

[English](README.md) | **日本語**

自分の音楽の好みを、評価とタグとデータ分析で掘り下げる、自分専用の Web アプリです。
聴いた曲に「好き・普通・好きではない」をつけ、タグや月ごとの変化から、どんな曲を好きになりやすいかを確かめます。画面は日本語です。

## できること

- **集める:** Spotify の保存した曲・よく聴く曲・最近聴いた曲を取り込む。検索や手動でも登録できる
- **評価する:** 1曲ずつ聴きながら、評価（任意で5段階）・主観タグ・コメントをつける
- **聴く:** ホームのレコードに針を落とすと、そこに書かれた Spotify の曲が鳴る。針を上げると止まる
- **ふりかえる:** ターンテーブルの曲目と、月ごとの盤が並ぶジュークボックスで好みの移り変わりを見る
- **分析する:** 好きになりやすいタグと、好きな曲が多いアーティストを見る
- **仮説を立てて選曲する:** Gemini が自分のタグと評価の集計から好みの仮説を立て、アプリが評価から当たり・はずれを計算する。仮説に合う評価待ちの曲を自動で選び、理由も出す。仮説のジャンルから新しい曲も探せる
- **プレイリスト:** 複数の星評価と公開範囲を選んで Spotify に作成し、プレイリストを一覧・再生する
- **管理する:** ライブラリの絞り込みと編集、タグの統合、CSV 出力、Spotify の連携解除

### Spotify の再生とプレイリスト

再生には Spotify の埋め込みプレーヤーを使います。ホームでは針が盤に乗ると自動で鳴ります。1曲終わっても次の曲に自動では進みません。
ブラウザは、ページを一度クリック・タップするかキーを押すまで音を出させません（スクロールは数えられません）。その前に針を乗せようとすると、針が溝の上で止まって盤の上に再生ボタンが出ます。画面のどこかを一度押すと針が下り、鳴りはじめます。パソコンの Chrome では、このサイトの「サイトの設定」で「音声」を「許可する」にすると、押さなくても鳴るようになります。Safari などでは、埋め込みプレーヤー自体の再生ボタンを押す必要がある場合があります。
全曲を聴けるか試聴になるかは、ブラウザの Spotify のログイン状態などで変わります。Spotify の曲 ID がない曲は再生できません。

プレイリストの一覧・作成には Spotify の追加権限が必要です。機能追加前に連携済みの場合は、データを削除せずに Spotify 画面から再連携してください。
星が未設定の曲や Spotify に紐付いていない曲はプレイリストの作成対象外です。

## 技術構成

| 層 | 技術 |
|---|---|
| フロントエンド | Next.js、React、TypeScript、three.js（react-three-fiber）、GSAP |
| バックエンド | Python 3.12 以上、FastAPI、SQLAlchemy、Alembic |
| データベース | ローカルは SQLite、本番などでは Postgres |
| 外部連携 | Spotify Web API、埋め込みプレーヤー、Gemini API（任意） |
| ホスティング | Vercel の Next.js と Python API のサービス |
| テスト | pytest、Ruff、mypy、Vitest、TypeScript、Next.js build |

## ディレクトリ構成

| パス | 中身 |
|---|---|
| `web/` | Next.js の画面。ターンテーブル、ジュークボックス、ライブラリ、分析、Spotify など |
| `backend/` | FastAPI のルート、DB、Spotify 連携、ログイン、分析 |
| `docs/` | [デプロイ手順](docs/deploy-vercel.md)、[API 一覧](docs/api.md)、[最初の設計](docs/phase1-design.md) |
| `vercel.json` | Vercel で画面と API を同じドメインに置く設定 |

## ローカルで動かす

必要なもの: Python 3.12 以上、[uv](https://docs.astral.sh/uv/)、Node.js。

リポジトリのルートから API を起動します。

```sh
cd backend
uv sync
MUSIC_TASTE_LOGIN_USERNAME=shim \
MUSIC_TASTE_LOGIN_PASSWORD_HASH="$(uv run music-taste hash-password)" \
MUSIC_TASTE_COOKIE_SECURE=false \
uv run uvicorn music_taste.api.main:app --port 8000
```

別のターミナルで、リポジトリのルートから画面を起動します。

```sh
cd web
npm install
npm run dev
```

ブラウザでは <http://localhost:3000> を開きます。開発サーバーは `127.0.0.1:3000` だとログインボタンなどが反応しない場合があります。
データは `backend/data/app.db`（SQLite）に入り、初回にテーブルが作られます。
設定は環境変数か `backend/.env` で変えられます。項目は [backend/.env.example](backend/.env.example) にあります。
Spotify は任意です。Client ID と Redirect URI もそこで設定します。`.env` はコミットしないでください。

## テスト

リポジトリのルートで実行します。

```sh
(cd backend && uv run pytest && uv run ruff check . && uv run mypy src)
(cd web && npm test && npm run typecheck && npm run build)
```

## デプロイ

[Vercel デプロイ手順](docs/deploy-vercel.md)に、Postgres・Vercel・Spotify で必要な設定をまとめています。
