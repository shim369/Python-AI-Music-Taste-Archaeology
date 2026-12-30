# AI Music Taste Archaeology

[English](README.md) | **日本語**

自分の音楽の好みを、評価とタグとデータ分析で掘り下げる、自分専用の Web アプリです。
聴いた曲に「好き・普通・好きではない」をつけ、タグや月ごとの変化から、どんな曲を好きになりやすいかを確かめます。画面は日本語です。

![ホーム画面。3Dのターンテーブルに今日の盤が載り、6曲のうち1曲目に針が落ちている](docs/screenshots/home.jpg)

| 次に聴く曲 | 月ごとのジュークボックス |
| --- | --- |
| ![次の曲のジャケットと、タグから作ったチャンネル、このあとに続く曲](docs/screenshots/listen.jpg) | ![月ごとのボタンが付いたジュークボックスと、Gemini が付けた好みの地層の名前](docs/screenshots/months.jpg) |

| 好みの分析 | 評価とタグ付け |
| --- | --- |
| ![好きな曲に多いタグ、評価と合わなかった仮説、立て直した仮説](docs/screenshots/analysis.jpg) | ![曲の評価画面。コメントから Gemini が出したタグの案が並ぶ](docs/screenshots/queue.jpg) |

ローカル環境で、実在の曲と Spotify の埋め込みプレーヤーを使って撮影しました。評価・タグ・コメントは架空のものです。楽曲情報とジャケット画像の提供元は Spotify で、権利は各権利者にあります。

## できること

- **集める:** Spotify の保存した曲・よく聴く曲・最近聴いた曲を取り込む。検索や手動でも登録できる
- **評価する:** 1曲ずつ聴きながら、評価（任意で5段階）・主観タグ・コメントをつける。コメントを書くと、Gemini がそこからタグの案を出す（任意）
- **聴く:** ホームに毎日1枚、自動で選んだ6曲の盤が出る。針を落とすと、上から順に鳴る
- **ふりかえる:** 月ごとの盤が並ぶジュークボックスで好みの移り変わりを見る。似た好みが続いた時期には、Gemini が「地層」の名前を付ける（任意）
- **分析する:** 好きになりやすいタグを見る。評価と合わなかった仮説は、Gemini と立て直せる（任意）
- **次に聴く曲:** 評価が0件でも曲が出て、終わりなく続く。好きなアーティスト、知っている曲の参加アーティスト、まだ評価していないアーティストを Spotify で検索し、ライブラリの外の曲を見つける。評価するほど選び方が変わる。自分のタグがチャンネルになり、Gemini が自分のタグ名と評価の集計から新しいチャンネルを考える
- **プレイリスト:** 複数の星評価と公開範囲を選んで Spotify に作成し、プレイリストを一覧・再生する
- **管理する:** ライブラリの絞り込みと編集、タグの統合、CSV 出力、Spotify の連携解除

### Spotify の再生とプレイリスト

再生には Spotify の埋め込みプレーヤーを使います。ホームではスクロールで針が盤に乗るとリストの一番上の曲が鳴り、曲が終わるか次へのボタンを押すと次の曲へ進みます。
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
| `docs/` | [API 一覧](docs/api.md)、[最初の設計](docs/phase1-design.md) |
| `vercel.json` | Vercel で画面と API を同じドメインに置く設定 |

## ローカルで動かす

必要なもの: Python 3.12 以上、[uv](https://docs.astral.sh/uv/)、Node.js。

リポジトリのルートから API を起動します。

```sh
cd backend
uv sync
[ -f .env ] || cp .env.example .env
uv run music-taste hash-password   # 出た値とユーザー名を .env に書いてから、次へ進む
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
設定は環境変数か `backend/.env` で変えられます。必要なのは、ログインのユーザー名とパスワードのハッシュだけです。ほかの項目は [backend/.env.example](backend/.env.example) にあります。
Spotify は任意です。Client ID と Redirect URI もそこで設定します。`.env` はコミットしないでください。
Vercel CLI があれば、ルートで `vercel dev` を実行して、本番と同じ振り分けで2つを一緒に動かすこともできます。

## テスト

リポジトリのルートで実行します。

```sh
(cd backend && uv run pytest && uv run ruff check . && uv run mypy src)
(cd web && npm test && npm run typecheck && npm run build)
```

Postgres でもテストするときは、次のように動かします。設定しないと SQLite で動き、Postgres 専用のテストはスキップされます。
指定した DB のテーブルはテストのたびに消えるので、本番の DB は指定しないでください。

```sh
docker compose up -d
cd backend
MUSIC_TASTE_TEST_POSTGRES_URL=postgresql://postgres:postgres@127.0.0.1:5432/music_test uv run pytest
```

## Vercel にデプロイする

画面（`web/`）と API（`backend/`）を1つの Vercel プロジェクトに置きます。Vercel の Services（ベータ版）を使い、同じドメインで `/api/...` を FastAPI に、それ以外を Next.js に送ります。

| 項目 | 内容 |
|---|---|
| 設定 | ルートの `vercel.json`。サービス `web` と `api`、振り分け、関数の場所 |
| API の入口 | `backend/main.py` の `app`。Python の関数として動き、最長60秒 |
| 関数の場所 | シンガポール（`sin1`）。DB との往復を短くするため、DB と同じ地域にする |
| Python の版と依存 | `backend/.python-version`、`backend/pyproject.toml`、`backend/uv.lock` |
| マイグレーション | 本番のデプロイで、API のビルドのとき `music-taste migrate --hosted` が走る。プレビューでは飛ばす。DB の接続先がなければ、警告を出して飛ばす |
| データベース | Postgres。Vercel の関数はファイルを残せないので SQLite は使えない。つながるまで API は 503 を返し、ログイン画面にもそう出る |

### 1. Postgres を用意する

Vercel のプロジェクトの Storage から Neon などの Postgres をつなぐと、`DATABASE_URL` が環境変数に入ります。ほかのサービスの Postgres でも、接続先を `DATABASE_URL` に入れれば動きます。

### 2. 秘密の値を作る

```sh
cd backend
uv sync
openssl rand -base64 48            # MUSIC_TASTE_SECRET_KEY
uv run music-taste hash-password   # MUSIC_TASTE_LOGIN_PASSWORD_HASH（パスワードは2回入力）
```

### 3. Vercel にプロジェクトを作る

New Project でこのリポジトリを取り込みます。Root Directory はルートのまま、Framework Preset なども変えません。`vercel.json` から `web` と `api` の2つが作られます。
DB がつながる前の最初のデプロイでは、ビルドログに `skipped database migrations` という警告が出ます。

### 4. 環境変数を入れる

Settings → Environment Variables に入れます。全項目の説明は [backend/.env.example](backend/.env.example) にあります。

| 変数 | 内容 |
|---|---|
| `DATABASE_URL` | Postgres の接続先。Neon 連携なら自動で入る。`MUSIC_TASTE_DATABASE_URL` でも可 |
| `MUSIC_TASTE_SECRET_KEY` | 手順2の乱数。Spotify のトークンを暗号化する。変えると Spotify にログインし直しになる |
| `MUSIC_TASTE_LOGIN_USERNAME` | ログインに使うユーザー名 |
| `MUSIC_TASTE_LOGIN_PASSWORD_HASH` | 手順2のハッシュ（パスワードそのものは置かない） |
| `MUSIC_TASTE_SPOTIFY_CLIENT_ID` | Spotify アプリの Client ID |
| `MUSIC_TASTE_SPOTIFY_REDIRECT_URI` | `https://<Vercel のドメイン>/api/spotify/callback` |
| `MUSIC_TASTE_GEMINI_API_KEY`（任意） | [Google AI Studio](https://aistudio.google.com/) で作る API キー。サーバーだけで使い、画面には出ない |
| `MUSIC_TASTE_GEMINI_MODEL`（任意） | Gemini のモデル名。例: `gemini-3.5-flash-lite` |

Gemini の2つがなくても、タグ案・仮説・地層の名前以外の機能は動きます。無料枠では、送った内容（自分のタグの名前、評価の集計、タグ案のボタンを押したときのコメント）が Google の製品の改善に使われます。

プレビュー（PR ごとのデプロイ）のビルドでは、マイグレーションは走りません。データを消すマイグレーションもあり、プレビューが本番の DB につながっていることがあるためです。見分けには `VERCEL_ENV` を使い、これがないとビルドを失敗させます。そのときは、環境変数の設定で「Automatically expose System Environment Variables」をオンにしてください。プレビューの画面からの書き込みは、つながっている DB に入ります。本番の DB に入れたくなければ、`DATABASE_URL` は Production だけに入れてください。その場合、プレビューの画面には「データベースがまだつながっていません」と出ます。

環境変数を入れたら、Deployments から最新のデプロイを Redeploy します。ビルドログに `database is at the latest revision` と出れば、マイグレーションは済んでいます。

### 5. Spotify の Redirect URI を登録する

[Spotify Developer Dashboard](https://developer.spotify.com/dashboard) のアプリの設定で、Redirect URIs に `MUSIC_TASTE_SPOTIFY_REDIRECT_URI` と同じ URL を足します。ローカルでも使うなら `http://127.0.0.1:3000/api/spotify/callback` も足します。

### 6. 手元のデータを移す（任意）

```sh
cd backend
uv run music-taste copy-db --source sqlite:///data/app.db --target "<本番の DATABASE_URL>"
```

- 両方の DB を最新のマイグレーションまで進めておきます。コピー先は空である必要があります。
- 曲・評価・評価履歴・タグ・分析・仮説をコピーします。Spotify のトークンはコピーしないので、デプロイ後に `/spotify` でもう一度ログインします。Spotify の曲名は、そのあと読み直されます。

### 7. 動作を確かめる

デプロイの URL を開いてログインし、ホームやライブラリにデータが出ることと、`/spotify` で Spotify にログインして戻ってこられることを確かめます。

## ログインのしくみ

- 自分専用の、1人分のユーザー名とパスワードです。`POST /api/auth/login` で HttpOnly・Secure・SameSite=Lax の Cookie が付きます。
- DB にはセッションのハッシュだけを保存します。ログアウトで無効になり、既定で14日で切れます。
- 15分のあいだに5回失敗すると、しばらくログインできなくなります。
- `/api/auth/...` と `/api/health` 以外の API は、ログインしないと使えません。

## ライセンス

[MIT License](LICENSE)
