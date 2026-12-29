# Web（Next.js）

アプリの画面です。データは FastAPI（`../backend/src/music_taste/api`）から取ります。

| パス | 画面 |
|---|---|
| `/` | ホーム（今日の盤）。毎日6曲を自動で選んだ盤で、スクロールで針が乗ると、リストの一番上から Spotify の埋め込みプレーヤーで鳴る |
| `/months` | 月ごとの盤（ジュークボックス）と、その月の曲目 |
| `/queue` | 評価待ちの曲を1曲ずつ評価・タグ付け（Spotify の曲は埋め込みプレーヤーで聴ける） |
| `/hypotheses` | 仮説と選曲。仮説から選んだ評価待ちの曲を聴いて評価でき、ジャンルで新しい曲も探せる。Gemini に仮説を立てさせ、評価から判定する |
| `/library` | ライブラリ（絞り込み、評価とタグの編集、削除、手動登録、CSV出力） |
| `/tags` | タグの作成・名前変更・統合・削除 |
| `/analysis` | 分析（評価の内訳、タグと好みの関係、好きな曲が多いアーティスト） |
| `/spotify` | Spotify のログイン、検索して登録、ライブラリから取り込み、連携解除 |
| `/login` | ログイン |

## ローカルで動かす

```sh
# 1. API（backend/ で）
uv sync
MUSIC_TASTE_LOGIN_USERNAME=shim \
MUSIC_TASTE_LOGIN_PASSWORD_HASH="$(uv run music-taste hash-password)" \
MUSIC_TASTE_COOKIE_SECURE=false \
uv run uvicorn music_taste.api.main:app --port 8000

# 2. 画面（web/ で）
npm install
npm run dev   # http://localhost:3000
```

`next dev` は `/api` を `http://127.0.0.1:8000` に転送するので、ブラウザからは同じ場所に見え、ログインの Cookie もそのまま使えます。転送先は `API_ORIGIN` で変えられます。Vercel では同じドメインに置き、`/api` はリポジトリのルートの `vercel.json` で FastAPI に送るので、この転送は使いません。

## しくみ

- `lib/songs.ts`: `/api/daily` の曲に番号を付けて、1つの曲目リストにします。曲を選ぶのは API 側（`backend/src/music_taste/services/daily`）です。
- `lib/deck.ts`: 針の下りぐあい（スクロール）と溝の位置（曲）から、カメラとアームの姿勢を決める関数です。
- `lib/useNeedleSound.ts`: 針の位置と Spotify の埋め込みプレーヤー（iFrame API）をつなぎます。針が乗ると再生、上がると停止です。ページを一度もクリックしていないあいだ、針は溝の上で待ち、音と一緒に下ります。ブラウザが音を止めているときは `is-waiting` になって盤の上に再生ボタンが出て、次のクリックやキーで再生します。それでも鳴らなければ `is-stuck` になり、プレーヤー自体を光らせます。
- `components/Turntable.tsx`: react-three-fiber の3Dプレーヤーです。毎フレーム ref を読んで動かします。盤やアームをクリックしても針を上げ下げでき、溝をクリックするとその曲目へ移ります。まわりのバーは針の進み具合を色で示し、再生中に動きます（音の波形は取れないので、実際の音量ではありません）。
- `components/TurntableHome.tsx`: 曲目、再生ボタン、次の曲へ進むボタンをまとめます。開いたとき針は盤の外で待ち、スクロールで盤に乗ると、リストの一番上の曲が鳴ります。上へ戻すと針が上がって止まり、もう一度乗せると続きから鳴ります。スクロールでは曲は変わりません。次へのボタンを押すか曲が終わると次の曲へ移り、最後の曲が終わると針を上げて止まります。評価はこの画面ではせず、`/queue` か `/library` で付けます。操作の説明は文章で出さず、読み上げ用の名前だけを付けています。
- `components/Jukebox.tsx`: 月ごとの盤をラックに並べます。ラベルは曲のある月が赤、ない月が灰色です。盤をクリックするか下の月を選ぶと、盤が持ち上がってレールの上を運ばれ、ホームと同じプレーヤーに置かれて、針が下りると回りだします。動きの順番と時間は `lib/jukebox.ts` にあり、時計は最初の1コマから進むので、読み込みに時間がかかっても初めから見えます。その月の曲目（そのとき付けた評価つき）は、選ぶとすぐに出ます。月が12より多いときは、選んだ月を含む12か月をラックに出します。
- 端末で「視差効果を減らす」（prefers-reduced-motion）がオンのときは、針が動く演出を省き、スクロールし終わると針が盤に乗ります。WebGL が使えないブラウザでは曲目だけを出します。
- `app/icon.svg` / `favicon.ico` / `apple-icon.png`: タブとスマホのホーム画面のアイコンです。`icon.svg` が元の絵で、ほかの2つはそこから書き出したものです。

## テスト

```sh
npm test          # 曲目の組み立て、針とラックの計算、画面の動き（jsdom）
npm run typecheck
npm run build
```

Spotify にログインしたあとは `/spotify` に戻ります（`MUSIC_TASTE_SPOTIFY_RETURN_PATH`、既定は `/spotify`）。ローカルで Spotify を試すときは、Spotify の Redirect URI に `http://127.0.0.1:3000/api/spotify/callback` を足し、`MUSIC_TASTE_SPOTIFY_REDIRECT_URI` を同じ値にします。
