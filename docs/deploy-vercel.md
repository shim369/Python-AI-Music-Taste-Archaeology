# Vercel にデプロイする

画面（Next.js、`web/`）と API（FastAPI、`backend/`）を、1つの Vercel プロジェクトに置きます。
Vercel の Services（ベータ版）を使い、同じドメインで `/api/...` を FastAPI に、それ以外を Next.js に送ります。

## しくみ

| 項目 | 内容 |
|---|---|
| 設定 | リポジトリのルートの `vercel.json`。サービス `web`（`web/`）と `api`（`backend/`）、`/api/(.*)` → `api`、`/(.*)` → `web` |
| API の入口 | `backend/main.py` の `app`（`main:app`）。Python の関数として動き、最長60秒 |
| 関数の場所 | シンガポール（`sin1`、`vercel.json` の `regions`）。Neon をシンガポールに作ったので、DB への往復を短くするため。DB を別の地域に作ったときは、その近くの地域に変える |
| Python の版と依存 | `backend/.python-version`（3.13）と `backend/pyproject.toml`・`backend/uv.lock` |
| マイグレーション | API のビルドのとき `music-taste migrate --hosted` が走る（`backend/pyproject.toml` の `[tool.vercel.scripts]`）。DB の接続先がまだないときは、警告を出してマイグレーションを飛ばす（ビルドは止めない） |
| データベース | Postgres（`DATABASE_URL`）。Vercel の関数はファイルを残せないので SQLite は使えない。DB がつながるまで、API は「データベースがまだつながっていません」（503）を返し、ログイン画面にもそう出る |
| ログイン | 自分専用のユーザー名とパスワード。Cookie は HttpOnly・Secure・SameSite=Lax |

## Shim さんがやること

アカウントの作成やダッシュボードの設定はこちらでは触っていません。上から順に進めてください。

### 1. Postgres を用意する

Vercel のプロジェクトの Storage（Marketplace）から Neon などの Postgres をつなぐと、`DATABASE_URL` が環境変数に入ります。
ほかのサービスの Postgres でも、接続先を `DATABASE_URL` に入れれば動きます。

### 2. 環境変数の値を作る（手元で）

```sh
cd backend
uv sync
openssl rand -base64 48            # → MUSIC_TASTE_SECRET_KEY
uv run music-taste hash-password   # → MUSIC_TASTE_LOGIN_PASSWORD_HASH（パスワードは2回入力）
```

### 3. Vercel にプロジェクトを作る

1. New Project でこのリポジトリを取り込みます。Root Directory はリポジトリのルートのまま（`vercel.json` がある場所）にします。
2. `vercel.json` の `services` が読まれ、`web` と `api` の2つが作られます。Framework Preset などは変えなくて大丈夫です。
   最初のデプロイは DB がつながる前に走るので、ビルドログに `skipped database migrations` という警告が出ます。手順4のあとにもう一度デプロイ（Redeploy）すると、そこでマイグレーションが走ります。
3. Services はベータ版です。取り込みの画面でうまく認識されないときは教えてください。

### 4. 環境変数を入れる（Settings → Environment Variables）

| 変数 | 内容 |
|---|---|
| `DATABASE_URL` | Postgres の接続先。Neon 連携なら自動で入る。`MUSIC_TASTE_DATABASE_URL` でも可 |
| `MUSIC_TASTE_SECRET_KEY` | 手順2の乱数。Spotify のトークンを暗号化する。変えると Spotify にログインし直しになる |
| `MUSIC_TASTE_LOGIN_USERNAME` | ログインに使うユーザー名 |
| `MUSIC_TASTE_LOGIN_PASSWORD_HASH` | 手順2のハッシュ（パスワードそのものは置かない） |
| `MUSIC_TASTE_SPOTIFY_CLIENT_ID` | Spotify アプリの Client ID |
| `MUSIC_TASTE_SPOTIFY_REDIRECT_URI` | `https://<Vercel のドメイン>/api/spotify/callback` |

仮説を立てる機能を使うときは、次の2つも入れます（なくても、ほかの機能とタグの傾向からの選曲は動きます）。

| 変数 | 内容 |
|---|---|
| `MUSIC_TASTE_GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/) で作る API キー。サーバーだけで使い、画面には出ない |
| `MUSIC_TASTE_GEMINI_MODEL` | モデル名。例: `gemini-3.8-flash`（2026年12月の料金ページでは無料枠あり） |

無料枠では、送った内容（自分のタグの名前と評価の集計）が Google の製品の改善に使われます。

プレビュー（PR ごとのデプロイ）でも API のビルドがマイグレーションを流します。
本番の DB をプレビューで書き換えないよう、`DATABASE_URL` は Production だけに入れるか、プレビュー用に別の DB（Neon ならブランチ）を入れてください。
Production だけに入れた場合、プレビューはマイグレーションを飛ばしてデプロイされ、画面には「データベースがまだつながっていません」と出ます。

環境変数を入れたら、Deployments から最新のデプロイを Redeploy します（環境変数は新しいデプロイから使われます）。ビルドログに `database is at the latest revision` と出れば、マイグレーションは済んでいます。

### 5. Spotify Developer Dashboard

アプリの設定の Redirect URIs に、`MUSIC_TASTE_SPOTIFY_REDIRECT_URI` と同じ URL を足します。
ローカルで試すときは `http://127.0.0.1:3000/api/spotify/callback` も足します。Streamlit 用だった `http://127.0.0.1:8501/` は消して構いません。

### 6. 手元のデータを Postgres に移す

```sh
cd backend
uv run music-taste copy-db --source sqlite:///data/app.db --target "<本番の DATABASE_URL>"
```

- 手元の DB は、これまでリポジトリのルートの `data/app.db` にありました。いまは `backend/data/` を使うので、先に `data/` の中身を `backend/data/` へ移すか、`--source sqlite:///../data/app.db` のように指定してください。
- 両方の DB を最新のマイグレーションまで進めてからコピーします。コピー先は空である必要があります（デプロイ前でも後でも可。デプロイ後なら表は空のまま作られています）。
- 曲・評価・評価履歴・タグ・分析・仮説をコピーします。Spotify のトークンはコピーしないので、デプロイ後に `/spotify` でもう一度ログインします。

### 7. 動作を確かめる

1. デプロイの URL を開くとログイン画面が出ます。手順2のユーザー名とパスワードでログインします。
2. ホームのターンテーブル、`/months` のジュークボックス、ライブラリなどにデータが出ることを確かめます。
3. `/spotify` で Spotify にログインし、`/spotify?spotify=connected` に戻ってくることを確かめます。

## ローカルで動かす

```sh
# API（backend/ で）
uv sync
MUSIC_TASTE_LOGIN_USERNAME=shim \
MUSIC_TASTE_LOGIN_PASSWORD_HASH="$(uv run music-taste hash-password)" \
MUSIC_TASTE_COOKIE_SECURE=false \
uv run uvicorn music_taste.api.main:app --port 8000

# 画面（web/ で）
npm install
npm run dev   # http://localhost:3000
```

ローカルでは接続先がなければ `backend/data/app.db`（SQLite）を使い、起動時にマイグレーションします。
Vercel CLI があれば、ルートで `vercel dev` を実行して本番と同じ振り分けで2つを一緒に動かすこともできます。

## Postgres でテストする

```sh
docker compose up -d
cd backend
MUSIC_TASTE_TEST_POSTGRES_URL=postgresql://postgres:postgres@127.0.0.1:5432/music_test uv run pytest
```

この変数を設定しないと、テストは SQLite で動き、Postgres 専用のテストはスキップされます。
指定した DB のテーブルはテストのたびに消えるので、本番の DB は指定しないでください。

## ログインのしくみ

- `POST /api/auth/login` に `{"username", "password"}` を送ると Cookie が付きます。
- DB にはセッションのハッシュだけを保存します。`POST /api/auth/logout` で無効になり、既定で14日で切れます。
- 15分のあいだに5回失敗すると、しばらくログインできなくなります。
- `/api/auth/...` 以外の API は、ログインしないと使えません。
