# Web API（ステップ2）

Next.js の画面から呼ぶ FastAPI です。`/api/health` と `/api/auth/login` 以外は、ログインしていないと 401 を返します。
エラーは `{"detail": "<画面に出す文>", "code": "<種類>"}` の形です。

起動（ローカル）:

```sh
MUSIC_TASTE_COOKIE_SECURE=false uv run uvicorn music_taste.api.main:app --reload
```

## ログイン

| メソッド | パス | 内容 |
|---|---|---|
| POST | `/api/auth/login` | `{"username", "password"}`。成功すると Cookie が付く（204） |
| POST | `/api/auth/logout` | ログアウト（204） |
| GET | `/api/auth/me` | ログイン中のユーザー名 |

## 曲・評価・タグ

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/api/tracks` | 一覧。`q`（曲名・アーティスト・アルバムの部分一致）、`verdict`（複数可）、`tag_id`（複数可、すべて含む曲）、`origin`、`tags_unreviewed` |
| POST | `/api/tracks` | 手動登録 `{"title", "artists": [...], "album"}`。同じ曲があれば 409 `duplicate_track` |
| GET / DELETE | `/api/tracks/{id}` | 1曲の取得・削除 |
| PUT / DELETE | `/api/tracks/{id}/rating` | 評価 `{"verdict", "score", "comment"}` の保存・取り消し |
| PUT | `/api/tracks/{id}/tags` | タグの置き換え `{"tag_ids": [...], "reviewed": true}` |
| GET | `/api/queue` | 評価待ちの件数と次の1曲。`skip` で飛ばす曲を指定 |
| POST | `/api/queue/{id}` | 評価とタグを一度に保存 `{"rating": {...}, "tag_ids": [...]}` |
| GET / POST | `/api/tags` | タグの一覧・作成 |
| PUT / DELETE | `/api/tags/{id}` | タグの名前変更・削除 |
| POST | `/api/tags/{id}/merge` | `{"target_id"}` に統合して、このタグを削除 |
| GET | `/api/export/tracks.csv` | 全曲の CSV |

### 曲名とジャケット

Spotify の曲について DB に残すのは Spotify ID と、自分で付けた評価・タグ・コメントだけです。曲名・アーティスト名・アルバム名・ジャケットの URL は、`GET /tracks?ids=`（50曲ずつ）で読み、写しを `spotify_cache` に1日だけ置きます（[Developer Terms](https://developer.spotify.com/terms) IV.3.1、`services/spotify/copies.py`）。

- 曲名を返す API は、写しがない曲や期限が切れた曲を先に読み直します。その日の最初の1回だけ遅くなります
- 読めないときも画面は開き、曲名は「（曲名を読めません）」になります。失敗したあと1分は Spotify に聞きません
- Spotify からなくなった曲は「（Spotify にない曲）」になります。評価とタグは残ります
- 期限の切れた写しは、次に読み直すときに消します
- 手動登録の曲名は自分で入力したものなので、そのまま残します
- 曲名を読めない曲がある間は、コメントに曲名が入っていないかを確かめられないため、Gemini には送りません（`names_unread`、503）

## 今日の盤（ホーム）

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/api/daily` | 今日の盤 `{"day", "songs": [{"track", "label", "answered"}]}`。その日はじめて開いたときに最大6曲を選んで保存し、日付が変わるまで同じ曲を返す |
| PUT | `/api/daily/{track_id}` | 盤の曲を評価する `{"verdict": "like" / "neutral" / "dislike"}`。コメントは残り、5段階評価は評価が変わったときだけ消える |

日付は `MUSIC_TASTE_TIMEZONE`（既定は Asia/Tokyo）で変わります。曲は Spotify で鳴らせるものから、次の順に選びます。

1. 仮説に合うタグを付けた評価待ちの曲（`services/hypothesis/picks.py`）
2. そのほかの評価待ちの曲
3. 前に「好き」と評価した曲（評価が古い順。評価待ちがなくなったとき）

同じアーティストは、ほかに曲があるあいだ2曲までです。評価しなかった曲は、ほかに曲があれば14日間は出ず、足りないときは最後に出た日が古い曲から戻ります。盤が6曲に足りない日は、曲を取り込むとその日のうちに足されます。選曲に AI は使わず、アーティストごとの「好き」の数も数えません（[Developer Policy](https://developer.spotify.com/policy) III.13）。

## 分析・月別（ジュークボックス）

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/api/analysis` | 分析レポート全体（内訳・タグ・好みの変化＋`monthly`）。アーティスト別・アルバム別の集計はしない |
| GET | `/api/months` | 月ごとの好き率。最初の月から最後の月まで、評価のない月も含む |
| GET | `/api/months/{YYYY-MM}` | その月の集計と曲目。`verdict_then` はその月に付けた評価 |

月は `MUSIC_TASTE_TIMEZONE`（既定は Asia/Tokyo）の暦月です。各曲は「最初に評価した月」に、そのとき付けた評価で数えます。あとで評価を変えても、過去の月の集計は変わりません。

## 次に聴く曲

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/api/next?station=&seen=` | 次に聴く曲を最大8曲。`seen`（くり返し可）は画面に出した曲の Spotify ID で、続きを取るときに渡す。`{"songs", "stations", "spotify", "gemini"}`。`track_id` が null の曲はまだライブラリにない |
| PUT | `/api/next/{spotify_id}` | 曲を評価する `{"verdict": "like" / "dislike" / null}`。ライブラリにない曲は追加してから評価する。null は評価の取り消し |

評価やタグが0件でも、Spotify の曲がライブラリに1曲あれば曲が出ます。`spotify` が `ok` のときは、1ページのうち最大6曲がライブラリにない曲です。Spotify はこのアプリにおすすめや関連アーティストを返さないので、次のアーティスト名で検索して探します。

1. 「好き」な曲のアーティスト
2. 知っている曲に参加しているアーティスト
3. ライブラリにあって、まだ評価していないアーティスト

「好きではない」だけが付いたアーティストは探しません。残りは評価待ちの曲で埋め、今日の盤の曲は最後に回します。Spotify につないでいないとき（`disconnected`）と検索に失敗したとき（`unavailable`）は、評価待ちの曲だけになります。評価待ちもなくなったら、前に聴いた曲が戻ります。

`stations` は曲をしぼるチャンネルで、Gemini の仮説と、「好き」な曲に付けたタグから作ります。

選曲に AI は使いません。Spotify の規約（[Developer Policy](https://developer.spotify.com/policy) III.13・III.14）に合わせ、アーティストやジャンルごとの集計や点数も作りません。出発点はいつも自分が評価かタグを付けた曲で、そのアーティスト名を検索に使うだけです。

## 仮説（Gemini）

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/api/hypotheses` | 仮説の一覧。判定はいまの評価から毎回計算する。`preview.built.payload` は次に Gemini へ送る内容そのもの、`preview.needed` は仮説を立てるまでに足りない曲数 |
| POST | `/api/hypotheses/generate` | Gemini に仮説を立てさせて保存する。`{"created", "known", "dropped"}`（新しい仮説・すでにある主張・知らないタグを使った答え） |
| POST | `/api/hypotheses/{id}/revise` | 評価と合わなかった仮説を Gemini で立て直す。`{"created", "known", "dropped", "refuted"}`。`refuted` は、いまの評価にもう合わないので保存しなかった案の数。新しい仮説が1つでもできたら、元の仮説は一覧から外れる。外れていない仮説には `not_refuted`（409）を返す |
| DELETE | `/api/hypotheses/{id}` | 仮説を外す。同じ主張はもう出ない（204） |

Gemini のエラーは `gemini_not_configured`（503）、`gemini_rejected`（502、キーかモデル名）、`gemini_rate_limited`（429）、`gemini_unavailable`・`gemini_bad_response`（502）、評価が足りないときは `not_enough_ratings`（409）です。
仮説のために Gemini に送れるのは `services/gemini/payload.py` の許可リストにある項目と、立て直しのときの仮説の主張（`services/hypothesis/prompt.py` の `RevisionPayload`）だけです（[設計 §2.4](phase1-design.md)）。選曲に AI は使いません。

## 好みの地層（Gemini）

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/api/strata` | `{"gemini_enabled", "ready", "payload", "strata"}`。`payload` は次に Gemini へ送る内容そのもの。`strata` は時期の名前と説明で、`start`・`end`（YYYY-MM、両端を含む）、`name`、`description`、`tags` |
| POST | `/api/strata/generate` | Gemini に時期を分けて名前を付けさせ、前の名前と入れ替える。返すものは GET と同じ |

評価とタグ付けの済んだ曲が3曲以上ある月だけを使い、「好き」な曲にタグが付いた月が2か月以上あると `ready` になります。足りないときは `not_enough_months`（409）です。送るのは、月ごとの評価数と「好き」の数、タグ名とその数だけです。
重なる時期、知らない月、その時期に「好き」と付けていないタグだけの案は捨てます。使える案がなければ、前の名前を残します。

## コメントからのタグ案（Gemini）

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/api/tag-suggestions` | `{"gemini_enabled"}` |
| POST | `/api/tag-suggestions` | `{"track_id", "comment"}` からタグの案を最大5個出す。`{"known", "new"}`（既存タグの ID と、新しいタグの名前）。タグの作成や曲への付与はしない |

送るのはコメントと既存タグの名前だけです。ライブラリの曲名・アーティスト名・その曲のアルバム名、またはリンクを含むコメントは送らず、`comment_not_sendable`（422）を返します。例外として、ほかの曲の2文字以下の曲名は、ふつうの言葉と区別できないため確かめません。ライブラリにない曲やアーティストの名前も見つけられません。そのほかのエラーは仮説と同じです。

## Spotify

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/api/spotify/status` | 設定済みか、接続中か、アカウント名。`songs` は Spotify の曲数、`songs_named` はそのうち曲名の写しがある曲数、`names_error` は読めなかった理由 |
| POST | `/api/spotify/login` | Spotify の同意画面の URL を返す。画面はこの URL に移動する |
| GET | `/api/spotify/callback` | Spotify から戻る先（`MUSIC_TASTE_SPOTIFY_REDIRECT_URI`）。終わると `MUSIC_TASTE_SPOTIFY_RETURN_PATH`（既定 `/spotify`）に `?spotify=connected` か `?spotify=error&reason=cancelled|failed|unavailable` に移動する |
| GET | `/api/spotify/search` | 検索 `q`, `offset`（1回10件まで）。登録済みの曲には `in_library: true` |
| POST | `/api/spotify/tracks` | 検索結果の1曲を登録 `{"spotify_id"}` |
| POST | `/api/spotify/import` | ライブラリから取り込み `{"sources": ["saved", "top_short", ...], "saved_max": 200}`。取り込み元ごとに保存するので、途中で失敗しても前の分は残る |
| GET | `/api/spotify/playlists` | 接続中のアカウントのプレイリスト一覧。`offset` で50件ずつ取得 |
| POST | `/api/spotify/playlists` | `{"name": "名前", "scores": [4, 5], "public": false}`。現在の星評価に一致する Spotify 曲で作成。Spotify ID がない曲は除外 |
| GET / POST | `/api/spotify/disconnect` | 連携解除で消えるものの件数 / 解除の実行（`{"confirm": true}` が必要） |

Spotify が未接続のときは 403 `spotify_login_required`、回数制限のときは 429 と `Retry-After` を返します。
プレイリスト機能には追加スコープが必要です。既存の接続はデータを削除せず Spotify 画面から再連携できます。作成後に曲の追加が失敗した場合、Spotify 側には空または一部だけ入ったプレイリストが残ります。
曲名などを表示する画面には、レスポンスの `attribution`（「楽曲情報: Spotify」）と Spotify へのリンクを出します。
