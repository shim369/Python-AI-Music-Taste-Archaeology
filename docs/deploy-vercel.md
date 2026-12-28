# Vercel で動かすための準備（ステップ1: DB・Spotify トークン・ログイン）

Streamlit をやめて Next.js + FastAPI を Vercel で動かすための土台です。
このステップではアプリの画面は変わりません。ローカルの Streamlit はこれまでどおり動きます。

## 変わったこと

| 項目 | これまで | これから |
|---|---|---|
| データベース | `data/app.db`（SQLite）だけ | 環境変数があれば Postgres。なければ今までどおり SQLite |
| マイグレーション | アプリ起動時に毎回 | SQLite のときだけ起動時。Postgres はデプロイ時に `music-taste migrate` |
| Spotify のトークン | `data/secrets/spotify_token.json` | DB の `spotify_tokens` テーブルに暗号化して保存。古いファイルは初回に DB へ移して削除 |
| ログイン | なし | Web API に自分専用のログイン（ユーザー名＋パスワード、Cookie） |

## 環境変数（Vercel に設定するもの）

| 変数 | 内容 |
|---|---|
| `DATABASE_URL` | Postgres の接続先。Vercel の Neon 連携を使うと自動で入る。`MUSIC_TASTE_DATABASE_URL` でも可 |
| `MUSIC_TASTE_SECRET_KEY` | 32文字以上の乱数。`openssl rand -base64 48` で作る。変えると Spotify の再ログインが必要 |
| `MUSIC_TASTE_LOGIN_USERNAME` | ログインに使うユーザー名 |
| `MUSIC_TASTE_LOGIN_PASSWORD_HASH` | `uv run music-taste hash-password` で作ったハッシュ（パスワードそのものは置かない） |
| `MUSIC_TASTE_SPOTIFY_CLIENT_ID` | Spotify アプリの Client ID |
| `MUSIC_TASTE_SPOTIFY_REDIRECT_URI` | `https://<Vercel のドメイン>/api/spotify/callback`（コールバックの画面はステップ2で作る） |

## Spotify Developer Dashboard

アプリの設定の Redirect URIs に、上の `MUSIC_TASTE_SPOTIFY_REDIRECT_URI` と同じ URL を追加します。
ローカル用の `http://127.0.0.1:8501/` は残したままで構いません。

## 手元のデータを Postgres に移す

```sh
uv run music-taste copy-db --source sqlite:///data/app.db --target "$DATABASE_URL"
```

- 両方の DB を最新のマイグレーションまで進めてからコピーします。コピー先は空である必要があります。
- 曲・評価・評価履歴・タグ・分析・仮説をコピーします。Spotify のトークンはコピーしないので、Vercel 側で Spotify にもう一度ログインします。

## デプロイ時のマイグレーション

```sh
uv run music-taste migrate
```

Vercel のビルドコマンドへの組み込みはステップ5で行います。

## Postgres でテストする

```sh
docker compose up -d
MUSIC_TASTE_TEST_POSTGRES_URL=postgresql://postgres:postgres@127.0.0.1:5432/music_test uv run pytest
```

この変数を設定しないと、テストは SQLite で動き、Postgres 専用のテストはスキップされます。
指定した DB のテーブルはテストのたびに消えるので、本番の DB は指定しないでください。

## ログインのしくみ

- `POST /api/auth/login` に `{"username", "password"}` を送ると、HttpOnly・Secure・SameSite=Lax の Cookie が付きます。
- DB にはセッションのハッシュだけを保存します。`POST /api/auth/logout` で無効になり、既定で14日で切れます。
- 15分のあいだに5回失敗すると、しばらくログインできなくなります。
- ステップ2で足す API はすべて `require_login` を付けて、ログインしないと使えないようにします。
