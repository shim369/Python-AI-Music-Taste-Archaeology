# Phase 1: 調査・設計レポート

> この設計のときの画面は Streamlit でした。いまは Next.js（`web/`）＋ FastAPI（`backend/`）で Vercel に置く形に変わっています。今の構成は [README](../README.ja.md) を見てください。

- 調査日: 2026-10-14
- 改訂: 2026-10-14 r2（ユーザー回答を反映）
- 対象: AI Music Taste Archaeology MVP
- ステータス: **合意済み（2026-10-14）**

## 改訂履歴

| 版 | 内容 |
|---|---|
| r1 | 初版 |
| r2 | Spotify Premium 契約済みを前提化。CSV インポートを廃止し、Spotify のライブラリ取り込みを MVP に格上げ。認証を PKCE に一本化。Gemini 送信データを「ユーザー入力由来の集計値＋仮名ID」に限定 |
| r3 | §1.5 にスパイク結果を追記（Phase 4） |
| r4 | Web 版で Gemini の仮説と選曲を実装。送る内容は §2.4 よりさらに絞り、仮名IDと時系列は送らない。`time_trend` のルールは未実装。Gemini が出すのは仮説の文章・タグ・ジャンル名で、判定と選曲は Python が行う |
| r5 | 「仮説と選曲」を「次に聴く曲」に作り直した。評価0件でも曲を出し、アーティスト名の検索でライブラリの外の曲も出す。仮説は曲をしぼるチャンネルになった |
| r6 | コメントからタグの案を出す機能を追加。ボタンを押したときだけ、コメントと既存タグの名前を Gemini に送る（§2.4） |
| r7 | 評価と合わなかった仮説を Gemini で立て直す機能を追加。送るのはタグ名、評価の集計、これまでの仮説の主張（タグ・指標・向き）と外れ方だけ |
| r8 | 好みの地層に名前を付ける機能を追加。月ごとの評価数・「好き」の数とタグ別の数を Gemini に送る（r4 では時系列を送らないとしていた） |
| r9 | 2027年1月7日から既存アプリにも適用される規約に合わせ、アーティスト別・アルバム別の集計をやめた（§2.5）。分析ページの表と、ホームの選曲の「好きなアーティスト」を外した |
| r10 | Spotify の曲名・アーティスト名・アルバム・ジャケットを DB に残すのをやめ、1日で消える写しだけにした（Developer Terms IV.3.1、`services/spotify/copies.py`）。ISRC・再生時間・リリース日は使っていなかったので取得もやめた。2026年12月に復活した `GET /tracks` の一括取得を使う。§6 の `artists`・`albums` は手動登録の曲だけに使う |
| r11 | r10 より前に保存した Spotify の情報を、マイグレーション `e2b7d15fa840` で消した。残すのは Spotify ID と、ユーザーの評価・タグ・コメント、手動登録の曲の言葉だけ。データを消すので、マイグレーションは本番のデプロイだけで走らせ、プレビューでは飛ばす |

---

## 0. 結論サマリー

| 項目 | 結論 |
|---|---|
| MVPの実現可能性 | **実現可能** |
| 楽曲の入手経路 | Spotify（検索、保存済み楽曲、トップ曲、最近再生した曲）。Spotify にない曲だけ手動で登録できる。**CSV インポートは作らない** |
| Spotify 認証 | **Authorization Code with PKCE に一本化**。Client Secret が不要になる |
| Spotify の利用範囲 | 楽曲の同定・表示・リンクと「評価待ち候補」の取得。音響特徴量・推薦・人気度は使えない |
| Gemini | 送るのは**ユーザー自身が入力した評価・タグから計算した集計値と仮名IDだけ**。Spotify 由来の値は送らない（§2.4） |
| Spotify なしでの動作 | 手動登録・評価・分析・仮説検証は Spotify 未接続でも動く |

---

## 1. 調査結果: Spotify Web API

### 1.1 2024年11月の制限（新規アプリ・開発モードに適用）

以下は**利用不可**として扱う。

- Audio Features / Audio Analysis
- Recommendations
- Related Artists
- Featured Playlists / Category's Playlists
- Spotify所有のアルゴリズム・エディトリアルプレイリスト
- 複数取得レスポンスの30秒プレビューURL

### 1.2 2026年2月の開発モード変更

| 項目 | 内容 |
|---|---|
| Premium | アプリ所有者のPremium契約が必須（**契約済みを確認**）。失効するとアプリが停止 |
| ユーザー数 | 新規アプリは1アプリあたり5ユーザーまで（個人利用なので問題なし） |
| Client ID | 1 → 25 / 開発者（2026年7月に緩和）。クォータは開発者アカウント単位で共有 |
| 削除された主なエンドポイント | `GET /tracks`・`/albums`・`/artists`（一括取得）、`/artists/{id}/top-tracks`、`/browse/new-releases`、`/browse/categories*`、`/users/{id}`、`/users/{id}/playlists`、`/markets` |
| 変更 | 保存・削除・含有確認は `/me/library` に統合。プレイリストの `tracks` → `items`（所有・共同編集のもののみ） |
| Search | `limit` 最大 50 → **10**、デフォルト 20 → 5 |
| 削除されたフィールド | Track: `popularity`, `available_markets`, `linked_from` / Album: `popularity`, `label`, `available_markets`, `album_group` / Artist: `popularity`, `followers` / User: `email`, `country`, `product` 等 |
| 復活 | Track / Album の `external_ids`（ISRC等）は2026年3月に復活 |
| 2026年5月 | `GET /me` に安定ID `account_id` 追加 |
| 2026年7月 | クォータ超過時の 429 に `reason: "QUOTA_EXCEEDED"` が付くようになった |

### 1.3 本アプリで使うエンドポイント

| 用途 | エンドポイント | スコープ | MVP |
|---|---|---|---|
| 楽曲検索 | `GET /search`（limit≦10、offsetでページング） | 不要 | **採用** |
| 単一楽曲の取得 | `GET /tracks/{id}` | 不要 | **採用**（一括取得は廃止のため1件ずつ、キャッシュ必須） |
| 保存済み楽曲の取り込み | `GET /me/tracks`（limit≦50、ページング） | `user-library-read` | **採用** |
| トップ曲の取り込み | `GET /me/top/tracks`（`time_range` で期間指定） | `user-top-read` | **採用** |
| 最近再生した曲の取り込み | `GET /me/player/recently-played`（最大50件） | `user-read-recently-played` | **採用** |
| 自分のプレイリストの取り込み | `GET /me/playlists`, `GET /playlists/{id}/items` | `playlist-read-private` | 後回し |
| ユーザー識別 | `GET /me`（`account_id`） | 不要 | **採用**（トークンと DB の対応付けに使う） |

取得する項目は、曲名、アーティスト名、アルバム名、ジャケット画像URL、Spotify URL、再生時間、ISRC、リリース日に限定する（I.1.1 データ最小化）。アーティストの `genres` は空のことがある前提で、保存も分析もしない。

**要求スコープ（MVP）**: `user-library-read`, `user-top-read`, `user-read-recently-played` の3つだけ。どれも読み取り専用で、ライブラリやプレイリストを変更する権限は要求しない。

### 1.4 認証方式: PKCE に一本化

| 案 | 評価 |
|---|---|
| Client Credentials | ユーザーのライブラリを読めないので、CSV を使わない方針では不十分 |
| Authorization Code（Client Secret あり） | ローカルアプリで Secret を持つ必要がある |
| **Authorization Code with PKCE** | **採用**。Secret 不要で、ユーザートークンで検索もできる |

実装上の注意:

- リダイレクトURIは `http://127.0.0.1:8501/`（`localhost` は不可、ループバックのみ HTTP 可）
- `.streamlit/config.toml` で `server.address = "127.0.0.1"` を設定する
- Spotify から戻ってくるとき Streamlit のセッションが新しくなり、`st.session_state` に入れた PKCE の verifier が消える。そのため **verifier は `state` をキーにして短時間だけサーバー側（DB）に保存**する
- リフレッシュトークンは `data/secrets/spotify_token.json`（パーミッション 600、Git 管理外）に保存する。DB と分けるのは、DB をバックアップしたときにトークンが一緒にコピーされないようにするため
- 「Spotify 連携を解除」ボタンで、トークンと Spotify 由来のデータを削除できるようにする（Policy I.1.2）

### 1.5 未確認事項（Phase 4 の最初にスパイクで確認）

1. 開発モードで上記3スコープと各エンドポイントが問題なく動くか
2. 開発モードのレート制限の実際の値（数値は公開されていないため `Retry-After` に従う実装にする）
3. 保存済み楽曲が数千曲ある場合の取り込み時間（1件ずつの取得は不要で、`/me/tracks` のページングで足りる見込み）

**スパイク結果（2026-10-15、開発モード・Premium アカウント）**

1. 3スコープはすべて付与された。`/me`、`/search`、`/tracks/{id}`、`/me/top/tracks`（3期間とも50件）、`/me/player/recently-played`（50件）、`/me/tracks` はすべて 200
   - `/search` の `limit=11` は `400 Invalid limit`。上限10は実際に適用されている
   - トラックに `popularity` はなく、`external_ids.isrc` はある。アルバムに `images` と `release_date` がある
   - トークンのリフレッシュでは新しい `refresh_token` は返らなかった（古いものを使い続ける実装が必要だった）
2. 通常のリクエストにはレート制限関連のヘッダーが付かない。上限値は確認できないため、429 の `Retry-After` に従う方針のまま
3. `/me/tracks` は50件のページで約0.24秒/ページ（302曲を7ページで1.4秒）。2,000曲でも40ページ・10秒程度の見込みで、取り込み上限2,000曲の設定で問題ない

---

## 2. 調査結果: Spotify Developer Policy（設計に影響する条項）

| 条項 | 内容 | 設計への影響 |
|---|---|---|
| I.1.1 | 必要なデータだけを取得・処理する | スコープ3つ。取得項目を限定。取り込みはユーザー操作時のみ |
| I.1.2 | Spotify連携を解除したらそのユーザーの個人データを削除する | 「連携解除＋Spotify由来データの削除」機能 |
| II.4.1 / II.4.2 | Spotifyのコンテンツであることを明示し、Spotifyへのリンクを添える | 楽曲カードに出典表示と Spotify リンク |
| II.4.3 / II.5 | メタデータやジャケットを単独の製品にしない | アプリの主題はユーザー自身の評価データ。メタデータは同定・表示用 |
| VI.2 | アプリ名を "Spot" で始めない | 問題なし |
| IV.2 | 開発者アプリの商用利用は不可 | 個人利用・ポートフォリオとして公開 |
| III.13 | Spotifyコンテンツやサービスを分析してはならない（ユーザープロファイル構築を含む） | **§2.5 参照** |
| III.14 | SpotifyコンテンツでAIモデルを学習させたり、AIモデルに取り込んだりしてはならない | **§2.4 参照** |

### 2.4 Gemini に送るデータ（III.14 対応）

**方針**: Gemini には**ユーザー自身が入力したデータから計算した値だけ**を送る。

| 送るもの | 送らないもの |
|---|---|
| 評価（好き／普通／好きではない）の件数・比率 | 曲名、アーティスト名、アルバム名 |
| 5段階評価の平均・分布 | Spotify ID、Spotify URL、ISRC、ジャケット画像 |
| タグ名（ユーザーが作った語彙）とタグ別の集計値 | アーティスト単位・アルバム単位の集計（※） |
| タグ付き曲の仮名ID（`T017` など、アプリ内で採番した連番） | 再生時間、リリース日などの Spotify 由来の属性 |
| 評価日時から計算した時系列の集計 | 取り込み元（トップ曲・最近再生など）の情報 |
| コメント（自由記述）。タグ案のボタンを押したときだけで、曲名・アーティスト名・リンクを含むものは送らない（r6） | |

※ アーティスト単位の集計は、仮名にしても「どの曲が同じアーティストか」という Spotify 由来の構造を含むため、保守的に送らない。r9 からは、アプリの中でも計算しない（§2.5）。

仮名IDは送信のたびに振り直すのではなく、アプリ内部の連番を使う（Spotify ID とは無関係）。Gemini の出力に含まれる仮名IDは Python 側で実際の曲に戻して表示する。

**この方針が規約違反にならないか**

断定はできません（法的助言ではありません）。ただし、判断材料は次のとおりです。

- 送るのは、ユーザーが自分で付けた評価・タグ・日時と、それを集計した数値だけ。これは III.14 が対象とする「Spotify Content」（Spotify が提供するメタデータ・音源・画像など）ではなく、ユーザー自身のデータだと考えるのが自然
- 仮名IDはアプリ内の連番で、Spotify ID から逆算できない
- Gemini はどの曲・どのアーティストかを知ることができない

以上から、**違反のリスクは低い**と判断します。残るリスクを減らすため、次の安全策を実装します。

1. ペイロード生成関数は、許可したフィールドだけを持つ Pydantic モデルで組み立てる（除外したい項目を列挙するのではなく、送ってよい項目だけを定義する）
2. ペイロードに Spotify 由来の文字列（曲名・アーティスト名・ID）が含まれないことを**テストで保証**する
3. 送信前に JSON をプレビュー表示し、ユーザーが確認してから送る
4. 実際に送った JSON を `analysis_runs.llm_payload` に保存し、後から監査できるようにする

Spotify が規約を明確化した場合などに備え、Gemini 機能は設定で完全に無効化できるようにしておく。

### 2.5 Spotify から取り込んだデータの分析（III.13 対応）

保存済み楽曲・トップ曲・最近再生した曲を取り込むと、「再生回数」や「トップ曲の順位」を分析したくなりますが、これは「Spotifyのサービスを分析してユーザーのプロファイルを作る」ことに近づきます。

**方針**: Spotify から取り込んだ曲は「**評価待ちの候補**」として扱うだけにする。

- 分析の対象はユーザーが入力した評価・タグだけ
- トップ曲の順位、再生日時、再生回数は保存しない（どの取り込み元から来たかだけを記録し、UI のフィルタに使う）
- Spotify の数値指標（人気度など）は保存しない
- アーティスト別・アルバム別に「好き」の数を数えない（r9）。評価はユーザーのものでも、だれの曲かは Spotify の情報なので、III.13 の分析に当たるおそれがある

---

## 3. 調査結果: Gemini API

### 3.1 無料枠

| 項目 | 内容 |
|---|---|
| 無料枠の対象 | Flash / Flash-Lite 系（例: 料金ページ上の `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-2.5-flash` など）。Pro系は2026年4月に無料枠から外れた |
| レート制限 | 公式の rate-limits ページに無料枠の数値表はなく、**AI Studio でプロジェクトごとに確認する方式**。「保証値ではない」と明記されている |
| データ利用 | **無料枠では送信内容が Google の製品改善に使われる**。有料枠では使われない |
| SDK | `google-genai`（最新 2.30.1、`from google import genai`） |
| API | **Interactions API が 2026年6月に GA となり新規推奨**。`generateContent` は「レガシーだが完全サポート」 |
| 構造化出力 | `response_format` に `mime_type: application/json` と Pydantic の `model_json_schema()` を渡す。JSON Schema のサブセットのみ対応、深いネスト不可。スキーマ準拠でも意味的な検証はアプリ側で必要 |

### 3.2 モデル選定方針

- モデル名は `GEMINI_MODEL` 環境変数で指定し、コードに既定値を書かない
- 未設定の場合は AI 機能を無効化し、設定方法を画面に表示する
- Phase 5 で SDK のモデル一覧取得機能を確認し、使える場合は UI で選択肢を出す
- 推奨は無料枠の Flash 系（出力は短い構造化 JSON なので Pro の推論力は不要）
- 呼び出しは `LLMClient` プロトコルの背後に隠し、Interactions / generateContent のどちらを使うかを差し替え可能にする（Phase 5 のスパイクで決定）

### 3.3 データ利用条件の UI 上の明示

§2.4 の方針で送信内容に曲名などは含まれないが、無料枠では送った内容が Google の改善に使われ得るため、AI Insights ページに常時表示する。

- 送信されるデータ項目の一覧
- 実際のペイロードのプレビュー
- 無料枠のデータ利用条件の注意書き

---

## 4. 機能スコープ

### 4.1 MVPに含める

| 領域 | 機能 |
|---|---|
| Spotify 連携 | PKCE 認証、検索して登録、保存済み楽曲・トップ曲・最近再生した曲の取り込み、キャッシュ、401/429/5xx 対応、出典表示、連携解除とデータ削除 |
| 手動登録 | Spotify にない曲のための最小限の登録（曲名・アーティスト名・任意でアルバム名） |
| 楽曲管理 | 一覧、検索・絞り込み（評価、タグ、取り込み元、未評価のみ）、削除、重複防止 |
| 評価 | 好き／普通／好きではない／未評価、任意の1〜5評価、コメント、評価日時、評価変更の履歴 |
| 評価キュー | 未評価曲を1曲ずつ表示して素早く評価・タグ付けする画面（取り込んだ曲が大量にあるため） |
| タグ | 自由に追加・編集・統合・削除できる主観タグ。楽曲ごとの「タグ付け完了」フラグ（§6.3） |
| 分析 | 依頼文 4.4 の 1〜7 すべて。サンプル数不足の警告と必要な追加件数の提示 |
| Gemini | 集計ペイロードの生成、プレビュー、構造化出力、検証、リトライ、失敗時のフォールバック |
| 仮説検証 | 仮説の保存、機械判定できるルール、根拠の保存、追加評価、再分析、支持／不支持／保留の判定 |
| データ管理 | DB バックアップ（ファイルコピー）、全データ削除、Spotify 由来データのみ削除、評価データの CSV エクスポート（取り込みではなく持ち出し用） |

### 4.2 MVPから外す・後回しにする

| 機能 | 理由 |
|---|---|
| CSV インポート | **ユーザーの判断で廃止**。楽曲は Spotify と手動登録で入れる |
| プレイリストの取り込み | スコープが1つ増える。保存済み楽曲・トップ曲で足りるか使ってから判断 |
| クラスタリング等の機械学習 | データが少ない段階では不安定。分析モジュールを差し替え可能にしておく |
| 音響特徴量による分析 | Spotify では取得できない |
| Spotify による推薦 | Recommendations API は使えない。代わりにローカルの未評価曲から Python が検証用の候補を選ぶ |
| Gemini が新しい曲名を提案する機能 | 曲の捏造につながり、§2.4 にも反する。提案は「条件」（例: タグXが付いた未評価曲）として出させる |
| 複数ユーザー対応・クラウドデプロイ | 個人のローカル利用が前提 |

> CSV エクスポートを残すのは、データの持ち出し・バックアップ（依頼文 §7）のためです。不要であれば削除します。

---

## 5. システム構成

```mermaid
flowchart TB
    subgraph UI["Streamlit UI (ui/pages)"]
        P1[Dashboard]
        P2[Music Library<br/>評価キューを含む]
        P3[Spotify Import]
        P4[Taste Analysis]
        P5[AI Insights]
        P6[Hypothesis Lab]
    end

    subgraph SVC["Services"]
        LIB[library service<br/>楽曲・評価・タグ]
        SPI[spotify import service<br/>取り込み・重複判定]
        ANA[analysis service<br/>pandas / NumPy]
        HYP[hypothesis service<br/>ルール評価・判定]
        SP[spotify client<br/>httpx + PKCE + cache]
        GM[gemini service<br/>payload builder / LLMClient]
    end

    subgraph DATA["Persistence"]
        REPO[repositories]
        DB[(SQLite<br/>data/app.db)]
        TOK[(data/secrets/<br/>spotify_token.json)]
        MIG[Alembic migrations]
    end

    UI --> SVC
    SPI --> SP
    SPI --> LIB
    LIB --> REPO
    ANA --> REPO
    HYP --> ANA
    HYP --> REPO
    GM --> ANA
    GM -->|評価・タグの集計値と仮名IDのみ| GEMINI[(Gemini API)]
    SP -->|PKCE / 読み取り専用スコープ| SPOTIFY[(Spotify Web API)]
    SP --> TOK
    REPO --> DB
    MIG --> DB
```

ページ構成は依頼文の「Data Import」を「Spotify Import」に置き換えた。

**依存の向き**: UI → services → repositories → DB。UI はビジネスロジックを持たず、services は Streamlit を import しない（テストしやすくするため）。

**外部APIの扱い**: Spotify と Gemini はそれぞれ Protocol の背後に置き、未設定・未接続のときは「無効化されたクライアント」を注入する。これにより、キーがなくても全ページが表示できる。

### 5.1 Spotify クライアントの実装方針

`spotipy`（2.26.0）ではなく、`httpx` による薄い自前クライアントを推奨する。

- 使うエンドポイントが6つと少ない
- 2026年2月の仕様変更（search の limit 上限など）に確実に追従できる
- 429 の `Retry-After` と `QUOTA_EXCEEDED`、401（トークン失効 → リフレッシュ）を明示的に扱える
- PKCE の verifier をサーバー側に保存する処理（§1.4）を自分で制御できる
- `respx` でモックしやすい
- トークンがログに出ないことを自分で保証できる

キャッシュは SQLite の `spotify_cache` テーブル（リクエストキー → レスポンスJSON、取得日時、有効期限）で行う。ユーザー固有のレスポンス（`/me/*`）はキャッシュせず、取り込み結果を楽曲テーブルに保存する。

---

## 6. データモデル案

```mermaid
erDiagram
    ARTIST ||--o{ TRACK_ARTIST : ""
    TRACK ||--o{ TRACK_ARTIST : ""
    ALBUM ||--o{ TRACK : ""
    TRACK ||--o{ TRACK_ORIGIN : ""
    TRACK ||--o| TRACK_RATING : ""
    TRACK ||--o{ RATING_EVENT : ""
    TRACK ||--o{ TRACK_TAG : ""
    TAG ||--o{ TRACK_TAG : ""
    ANALYSIS_RUN ||--o{ HYPOTHESIS : ""
    HYPOTHESIS ||--o{ HYPOTHESIS_EVIDENCE : ""
    HYPOTHESIS ||--o{ HYPOTHESIS_CHECK : ""
    ANALYSIS_RUN ||--o{ HYPOTHESIS_CHECK : ""

    ARTIST {
        int id PK
        string name
        string normalized_name
        string spotify_id UK "nullable"
        string metadata_source "manual|spotify"
        datetime spotify_fetched_at "nullable"
    }
    ALBUM {
        int id PK
        string title
        string spotify_id UK "nullable"
        string image_url "nullable"
        string release_date "nullable"
        string metadata_source
    }
    TRACK {
        int id PK "仮名IDの元（T + id）"
        string title
        string normalized_key UK "正規化した曲名+主アーティスト"
        int album_id FK "nullable"
        string spotify_id UK "nullable"
        string spotify_url "nullable"
        string isrc "nullable"
        int duration_ms "nullable"
        string metadata_source "manual|spotify"
        datetime tags_reviewed_at "nullable"
        datetime created_at
    }
    TRACK_ORIGIN {
        int track_id PK,FK
        string origin PK "search|saved|top_short|top_medium|top_long|recent|manual"
        datetime first_seen_at
    }
    TRACK_ARTIST {
        int track_id PK,FK
        int artist_id PK,FK
        int position
    }
    TRACK_RATING {
        int id PK
        int track_id FK,UK
        string verdict "like|neutral|dislike|unrated"
        int score "1-5 nullable"
        string comment "nullable"
        datetime rated_at
        datetime updated_at
    }
    RATING_EVENT {
        int id PK
        int track_id FK
        string verdict
        int score "nullable"
        datetime occurred_at
    }
    TAG {
        int id PK
        string name UK
        string description "nullable"
        datetime created_at
    }
    TRACK_TAG {
        int track_id PK,FK
        int tag_id PK,FK
        datetime created_at
    }
    ANALYSIS_RUN {
        int id PK
        string kind "stats|ai|recheck"
        datetime started_at
        string status "ok|error"
        int n_tracks
        int n_rated
        json stats_snapshot
        json llm_payload "送信した内容そのもの"
        string llm_model "nullable"
        json llm_raw_response "nullable"
        string error_message "nullable"
    }
    HYPOTHESIS {
        int id PK
        int analysis_run_id FK
        string title
        string description
        json rule "機械判定用ルール"
        string uncertainty_note
        string next_action
        string status "untested|supported|not_supported|inconclusive|archived"
        datetime created_at
    }
    HYPOTHESIS_EVIDENCE {
        int id PK
        int hypothesis_id FK
        string stance "support|counter"
        string origin "ai_claim|computed"
        string statement
        json metric "数値と件数"
        json track_ids "nullable"
    }
    HYPOTHESIS_CHECK {
        int id PK
        int hypothesis_id FK
        int analysis_run_id FK
        json result "効果量・区間・件数"
        string verdict
        datetime checked_at
    }
```

このほか、補助テーブルとして `spotify_cache`（APIレスポンスのキャッシュ）と `oauth_pending`（PKCE の state と verifier、10分で失効）を置く。

### 6.1 設計判断

- **Spotify 由来とユーザー入力の分離**: メタデータ系（Artist / Album / Track）は `metadata_source` と `spotify_fetched_at` で出所を持つ。評価・タグ・コメントは別テーブルで、すべてユーザー入力
- **取り込み元は別テーブル**: 同じ曲が「保存済み」と「トップ曲」の両方から来ることがあるため `track_origins` で多対多にする。順位や再生日時は保存しない（§2.5）
- **評価は「現在値」と「履歴」を分ける**: `track_ratings`（1曲1行、一意制約）と、追記のみの `rating_events`。嗜好の変化（要件 4.4-6）は履歴から計算する
- **アーティストは多対多**: フィーチャリングに対応。重複判定には主アーティスト（position=0）を使う
- **AI の主張と計算結果を分ける**: `hypothesis_evidence.origin` で `ai_claim` と `computed` を区別し、UI で見た目を分ける
- **送信内容の監査**: `analysis_runs.llm_payload` に実際に送った JSON を保存する
- **連携解除時の削除**: `metadata_source = spotify` の楽曲を削除するとき、評価・タグも消えることを明示して確認を取る（評価だけ残す選択肢は、曲名が消えると意味がなくなるため用意しない）
- **マイグレーション**: Alembic を導入する（SQLite の ALTER 制約に対応するため batch mode を使う）

### 6.2 重複判定

1. `spotify_id` が一致 → 同一曲（DB の一意制約）。取り込み時は `track_origins` に取り込み元を追加するだけ
2. `normalized_key` が一致 → 同一曲（NFKC 正規化、casefold、空白の統一、主アーティスト名との結合）。主に手動登録した曲と Spotify の曲の突き合わせ
3. 「feat.」や「- Remastered」等を除いた弱い一致 → **重複候補として提示するだけ**（別バージョンを誤って統合しないため）

### 6.3 タグが付いていないことの扱い

「タグが付いていない」ことは「その特徴がない」ことを意味しない。そこで `tracks.tags_reviewed_at` を設ける。

- タグ付け完了マークがある曲: タグの有無を「ある／ない」として比較に使う
- マークがない曲: そのタグについては**不明**として比較から除外する

評価キューでは「評価＋タグ付け完了」を1操作で記録できるようにする。

---

## 7. 分析と仮説判定の設計

### 7.1 統計の方針（MVP）

- 依存を増やさないため **SciPy は入れず NumPy で実装**する
- 比率の不確実性は **Wilson スコア区間**、群間差は **ブートストラップ区間**（乱数シード固定でテスト可能）
- しきい値（最小サンプル数など）は `config` に置き、UI に表示する
- すべての集計結果に `n` を付ける。`n < 最小件数` の場合は「参考値」として表示し、あと何件の評価が必要かを出す
- 文言は「〜の傾向が見られる（n=12）」とし、因果を示す表現は使わない

### 7.2 仮説のルール（Gemini は自然言語と一緒にこれを出力する）

```json
{
  "type": "tag_effect",
  "tag": "ギターの質感",
  "metric": "like_rate",
  "direction": "higher"
}
```

| type | 意味 | 生成元 |
|---|---|---|
| `tag_effect` | タグありの曲は、タグなし（タグ付け完了済み）の曲より指標が高い／低い | Gemini・ユーザー |
| `tag_pair_effect` | タグAとタグBが両方付いた曲は指標が高い／低い | Gemini・ユーザー |
| `time_trend` | あるタグの曲の好き率が、評価時期の前半と後半で変化した | Gemini・ユーザー |
| `artist_effect` | 特定アーティストの曲は指標が高い／低い | **ユーザーのみ**（§2.4 によりアーティスト情報は Gemini に渡さないため） |

指標は `like_rate`（好きの割合）と `mean_score`（5段階評価の平均）。Gemini がこれ以外の形式を出した場合は「機械判定不可」として保存し、判定は保留のままにする。

ユーザーが Hypothesis Lab で自分で仮説を登録することもできる（同じルール形式）。

### 7.3 判定（Python側）

| 判定 | 条件（初期値、設定で変更可） |
|---|---|
| 保留（inconclusive） | どちらかの群が5件未満、または差の95%区間が0をまたぐ |
| 支持（supported） | 両群5件以上、差の区間が仮説の方向で0を含まない |
| 不支持（not_supported） | 両群5件以上、差の区間が逆方向で0を含まない、または区間が「実質ゼロ」の範囲（±0.1）に収まる |

Gemini の文章は判定に使わない。表示するのは「AI の主張」と「Python の再計算結果」の両方で、食い違いがあれば警告を出す。

### 7.4 「次に評価すべき曲」

- Gemini には条件だけを出させる（例: 「タグ X が付いた未評価曲を3曲」「タグ付け未完了の曲のタグ付け」）
- 候補曲はローカル DB から Python が選び、評価キューに入れる。足りなければ Spotify 検索・取り込みへ誘導する

### 7.5 Gemini 出力の検証パイプライン

1. Pydantic スキーマで JSON をパース（形式不正なら1回だけ再試行し、それでも失敗したらエラーとして保存）
2. 出力中の仮名ID・タグ名がペイロードに存在するかを検証（存在しないものは除外して警告）
3. 出力中の件数・比率を Python の集計値と照合（食い違う数値は「AI の記述」として扱い、計算値を並べて表示）
4. ルールを Python で評価し、初回判定を記録

---

## 8. ディレクトリ構成案

```
.
├── src/music_taste/            # src レイアウトではパッケージ名が必要
│   ├── config/                 # pydantic-settings、しきい値
│   ├── database/               # engine, session, ORM モデル
│   ├── repositories/
│   ├── schemas/                # Pydantic（Spotify応答、LLM入出力、仮説ルール）
│   ├── services/
│   │   ├── library/            # 楽曲・評価・タグ・重複判定
│   │   ├── analysis/
│   │   ├── hypothesis/
│   │   ├── spotify/            # client, auth (PKCE), importer
│   │   ├── gemini/             # payload builder, client, validator
│   │   └── data_admin/         # バックアップ、削除、エクスポート
│   ├── ui/
│   │   ├── app.py              # st.navigation のエントリポイント
│   │   ├── pages/
│   │   └── components/
│   └── utils/
├── migrations/                 # Alembic
├── tests/
│   ├── unit/
│   ├── integration/            # インメモリ SQLite
│   └── fixtures/               # Spotify / Gemini のモック応答
├── data/                       # app.db, backups/, secrets/（.gitignore 対象、.gitkeep のみ管理）
├── docs/
├── .streamlit/config.toml      # server.address=127.0.0.1
├── .env.example
├── .gitignore
├── pyproject.toml
└── README.md
```

**依頼文からの変更点と理由**

| 変更 | 理由 |
|---|---|
| `src/` 直下に `music_taste/` パッケージを置く | src レイアウトでは import 名が必要。`src.config` のような import を避ける |
| `models/` を廃止し、ORM は `database/`、Pydantic は `schemas/` に置く | 「models」が ORM・Pydantic・LLM のどれを指すか曖昧になるため |
| `services/hypothesis/` と `services/data_admin/` を追加 | 仮説判定とデータ削除・バックアップは独立した責務で、テスト対象として大きいため |
| CSV インポート用のモジュールを置かない | CSV インポート廃止のため。エクスポートは `data_admin/` に含める |
| `migrations/` を追加 | Alembic |
| `ui/components/` を追加 | 楽曲カード（出典表示つき）などをページ間で共有するため |

---

## 9. 技術スタックと依存関係

| 用途 | 採用 | 最新版（2026-10-14時点） | 備考 |
|---|---|---|---|
| Python | 3.13（`requires-python >=3.12`） | — | ローカルは 3.9 のため uv で取得する |
| パッケージ管理 | uv | 0.11.28 | 導入済み |
| UI | streamlit | 1.65.0 | |
| ORM | SQLAlchemy | 2.1.4 | |
| マイグレーション | alembic | 1.20.0 | |
| バリデーション | pydantic, pydantic-settings | 2.14.1, 2.15.0 | |
| データ処理 | pandas, numpy | 3.0.6 | pandas 3 は Copy-on-Write と新しい文字列型が既定 |
| 可視化 | plotly | 7.1.0 | |
| HTTP | httpx | — | Spotify クライアント用 |
| LLM | google-genai | 2.30.1 | Phase 5 で追加 |
| 開発用 | pytest, ruff, mypy, respx | 9.1.1, 0.17.0, 2.4.0 | |

追加しないもの: spotipy（§5.1）、scipy・scikit-learn（MVP では不要）、python-dotenv（pydantic-settings が `.env` を読める）。

---

## 10. Phase ごとの完了条件

依頼文から Phase 3 と Phase 4 の内容を入れ替えた（CSV がなくなったため、Phase 3 の入力手段は手動登録のみ）。

| Phase | 内容 | 完了条件 |
|---|---|---|
| 1 調査・設計 | 本書 | 本書にユーザーが合意 |
| 2 基盤 | uv、構成、設定、DB、Alembic、Ruff、mypy、pytest | `uv run pytest` / `ruff check` / `ruff format --check` / `mypy src` がすべて成功。`alembic upgrade head` で空の DB が作られる。`streamlit run` で6ページの空画面が表示される。`.env` と `data/` が Git の対象外 |
| 3 基本機能 | 手動登録、評価、タグ、評価キュー、分析、UI | Spotify と Gemini なしで、手動登録 → 評価 → タグ → 分析表示ができる。重複登録・データ不足のテストが通る。リポジトリとサービスのカバレッジ 85% 以上 |
| 4 Spotify | PKCE、検索、3種類の取り込み、キャッシュ、エラー処理、連携解除 | スパイクで §1.5 を確認済み。実際の自分のアカウントで取り込みができる。モックテストで 401（リフレッシュ）/429/5xx/タイムアウト/未接続を確認。同じ曲を2回取り込んでも重複しない。出典表示とリンクがある。連携解除でトークンと Spotify 由来データが消える |
| 5 Gemini | ペイロード、プロンプト、構造化出力、エラー処理 | ペイロードに曲名・アーティスト名・Spotify ID が含まれないことをテストで保証。形式不正・存在しないID・数値の食い違い・キー未設定・429・通信エラーのテストが通る。送信前プレビューがある |
| 6 仮説検証 | 保存、根拠、ユーザー仮説、追加評価、再分析 | 境界値（4件/5件、区間が0をまたぐ等）で判定がテストされている。再分析で `hypothesis_checks` に履歴が残る。AI の主張と計算値が UI で区別されている |
| 7 品質 | テスト、型、セキュリティ、README | mypy strict がエラーなし。ログに秘密情報が出ないことをテストで確認。README の全項目を記載。バックアップと削除の手順を確認済み。GitHub Actions で lint とテストが成功 |

各 Phase は小さなコミットに分け、Phase の終わりにテスト結果を報告してから次に進む。

---

## 11. 技術的リスクと対策

| # | リスク | 影響 | 対策 |
|---|---|---|---|
| R1 | Spotify Policy III.14（AI への取り込み禁止） | Gemini 連携 | §2.4。送ってよい項目だけを定義したモデルでペイロードを組み立て、テストで保証。監査ログ。Gemini 機能は無効化できる |
| R2 | Spotify Policy III.13（Spotify サービスの分析禁止） | 取り込み・分析機能 | §2.5。取り込んだ曲は評価候補として扱うだけ。順位・再生回数・人気度は保存しない |
| R3 | Premium の失効 | Spotify 機能が止まる | 取り込み済みの曲と評価はローカルに残る。手動登録で続けられる |
| R4 | Spotify の仕様がさらに変わる | 取得の失敗 | 使うエンドポイントを最小化。レスポンスは Pydantic で緩く（任意フィールド）パース。変更履歴へのリンクを README に記載 |
| R5 | Search の limit が10件 | 検索のUX低下 | offset によるページングと「さらに表示」、キャッシュ |
| R6 | OAuth のリダイレクトで Streamlit のセッションが切れ、PKCE の verifier が失われる | ログインできない | verifier を `state` をキーにして DB に短期保存（§1.4）。Phase 4 のスパイクで最初に検証 |
| R7 | 取り込みで数百〜数千曲が入り、評価しきれない | 「未評価」ばかりになる | 評価キュー、取り込み元での絞り込み、未評価曲は分析から除外して件数を表示 |
| R8 | Gemini 無料枠の制限が不明・変動 | AI 機能が止まる | 制限値をハードコードしない。429 は待ち時間を表示して手動再試行。結果を DB に保存し、再表示では API を呼ばない |
| R9 | 無料枠では送信内容が Google の改善に使われる | プライバシー | 送るのは集計値とタグ名のみ。コメントは送らない。送信前プレビュー、UI と README での明示 |
| R10 | Gemini の数値の捏造・存在しないIDの出力 | 誤った仮説 | §7.5 の検証パイプライン。判定は Python のみ |
| R11 | Interactions API と generateContent の選択 | SDK の書き方が変わる | `LLMClient` で隠蔽。Phase 5 のスパイクで決定 |
| R12 | 評価件数が少なく判定がずっと「保留」 | 体験の低下 | 必要な追加件数を表示し、検証に効く未評価曲を評価キューの先頭に出す |
| R13 | 正規化の誤りで別の曲を統合してしまう | データ破損 | 自動統合は強い一致のみ。弱い一致は候補提示だけ |
| R14 | SQLite の同時書き込み（Streamlit の再実行） | ロックエラー | セッションをリクエストごとに作成。WAL モード |
| R15 | トークンがログ・例外・バックアップに漏れる | セキュリティ | `SecretStr` を使用。ログフィルタ。httpx の例外メッセージをマスク。トークンは DB と別ファイル（600）。テストで検証 |

---

## 12. 確認済み事項

| 質問 | 回答 | 反映先 |
|---|---|---|
| Spotify Premium | 契約済み | §1.2、Phase 4 |
| CSV の利用 | 取り込みには使わない | §4.2、§8、§10 |
| Gemini への送信方針 | 規約違反にならない範囲で、仮名IDと集計値のみを送る | §2.4 |
| Gemini の料金枠 | 無料枠前提 | §3.3、R9 |
| CSV エクスポート | 残す（持ち出し・バックアップ用） | §4.1 |

Phase 1 は完了。

---

## 参考資料

- [Introducing some changes to our Web API (2024-11-27)](https://developer.spotify.com/blog/2024-11-27-changes-to-the-web-api)
- [Update on Developer Access and Platform Security (2026-02-06)](https://developer.spotify.com/blog/2026-02-06-update-on-developer-access-and-platform-security)
- [February 2026 Web API Dev Mode Changes - Migration Guide](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide)
- [Web API Changelog - February 2026](https://developer.spotify.com/documentation/web-api/references/changes/february-2026)
- [Web API Changelog - March 2026](https://developer.spotify.com/documentation/web-api/references/changes/march-2026)
- [Web API Changelog - May 2026](https://developer.spotify.com/documentation/web-api/references/changes/may-2026)
- [Web API Changelog - July 2026](https://developer.spotify.com/documentation/web-api/references/changes/july-2026)
- [Spotify Redirect URIs](https://developer.spotify.com/documentation/web-api/concepts/redirect_uri)
- [Spotify Developer Policy](https://developer.spotify.com/policy)
- [Spotify community: February 2026 update thread](https://community.spotify.com/t5/Spotify-for-Developers/February-2026-Spotify-for-Developers-update-thread/td-p/7330564)
- [TechCrunch: Spotify changes developer mode API (2026-02-06)](https://techcrunch.com/2026/02/06/spotify-changes-developer-mode-api-to-require-premium-accounts-limits-test-users/)
- [Gemini API Pricing](https://ai.google.dev/gemini-api/docs/pricing)
- [Gemini API Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
- [Gemini API Structured output](https://ai.google.dev/gemini-api/docs/structured-output)
- [Gemini Interactions API](https://ai.google.dev/gemini-api/docs/interactions)
