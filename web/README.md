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
- `app/months/page.tsx`: ジュークボックスの本体です。1から12の月のボタンを押すと、その月の盤と曲目の札が替わります。曲のない月のボタンは押せません。札は8枚ずつで、9曲以上ある月は左右の丸いボタンでめくります。評価した曲が2年以上にわたるときだけ、ボタンの下に年の切り替えが出ます。年を変えると同じ月が、その年に曲がなければその年の最後の月が選ばれます。本体、札、ボタンは HTML と CSS で、寸法は CSS の `--u` にそろえています。
- `components/Jukebox.tsx`: 窓の中の3Dです。その年の盤が並び、選んだ盤が中央で正面を向いて回ります。月を変えると、間の盤をめくるように動きます。盤をクリックしても選べます。並び方と動く時間は `lib/jukebox.ts` にあり、盤どうしがぶつからないことをテストで確かめています。
- 端末で「視差効果を減らす」（prefers-reduced-motion）がオンのときは、針が動く演出を省き、スクロールし終わると針が盤に乗ります。ジュークボックスの盤も動かず、すぐに入れ替わります。WebGL が使えないブラウザでは、ホームは曲目だけを、ジュークボックスは平らな盤を出します。
- `app/icon.svg` / `favicon.ico` / `apple-icon.png`: タブとスマホのホーム画面のアイコンです。`icon.svg` が元の絵で、ほかの2つはそこから書き出したものです。

## テスト

```sh
npm test          # 曲目の組み立て、針とラックの計算、画面の動き（jsdom）
npm run typecheck
npm run build
```

Spotify にログインしたあとは `/spotify` に戻ります（`MUSIC_TASTE_SPOTIFY_RETURN_PATH`、既定は `/spotify`）。ローカルで Spotify を試すときは、Spotify の Redirect URI に `http://127.0.0.1:3000/api/spotify/callback` を足し、`MUSIC_TASTE_SPOTIFY_REDIRECT_URI` を同じ値にします。
