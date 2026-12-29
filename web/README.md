# Web（Next.js）

アプリの画面です。データは FastAPI（`../backend/src/music_taste/api`）から取ります。

| パス | 画面 |
|---|---|
| `/` | ホーム（ターンテーブル）。針が乗った曲目の曲が Spotify の埋め込みプレーヤーで鳴り、針を上げると止まる |
| `/months` | 月ごとの盤（ジュークボックス）と、その月の曲目 |
| `/queue` | 評価待ちの曲を1曲ずつ評価・タグ付け（Spotify の曲は埋め込みプレーヤーで聴ける） |
| `/hypotheses` | 仮説と選曲。仮説から選んだ評価待ちの曲を聴いて評価でき、ジャンルで新しい曲も探せる。Gemini に仮説を立てさせ、評価から判定する |
| `/library` | ライブラリ（絞り込み、評価とタグの編集、削除、手動登録、CSV出力） |
| `/tags` | タグの作成・名前変更・統合・削除 |
| `/analysis` | 分析（内訳、月別、タグ、アーティスト、好みの変化） |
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

- `lib/tracklist.ts`: 分析レポートからレコードの曲目を作ります。SIDE A は今の好み（好き率、いちばん効いているタグ、いちばん好き率の高い月、評価待ち）、SIDE B は変化（最初と最近の好き率の差、いちばん好き率の高いアーティスト）です。データが足りない項目は出しません。
- `lib/deck.ts`: スクロールの進み具合から、カメラ・針・盤の裏返しと「いま針の下にある曲目」を決める関数です。3D と音の両方がこれを読むので、見た目と音がずれません。
- `lib/songs.ts`: 曲目ごとに鳴らす曲を選びます。タグの曲目はそのタグの「好き」な曲、月はその月に評価した「好き」な曲、アーティストはその人の曲、評価待ちは未評価の曲、それ以外は「好き」な曲からランダムです。曲目に合う曲がなければ「好き」な曲から選びます。`tracklist.ts` の曲目に `song` を足せば、選び方を変えられます。
- `lib/useNeedleSound.ts`: 針の位置と Spotify の埋め込みプレーヤー（iFrame API）をつなぎます。針が乗ると再生、上がると停止です。ブラウザが音を止めているときは `is-waiting` になり、次のクリックやキーで再生します。それでも鳴らなければ `is-stuck` になり、プレーヤー自体を光らせます。
- `components/Turntable.tsx`: react-three-fiber の3Dプレーヤーです。毎フレーム ref を読んで動かします。盤やアームをクリックしても針を上げ下げでき、溝をクリックするとその曲目へ移ります。まわりのバーは針の進み具合を色で示し、再生中に動きます（音の波形は取れないので、実際の音量ではありません）。
- `components/TurntableHome.tsx`: スクロールの位置（GSAP ScrollTrigger）、曲目、再生ボタンをまとめます。操作の説明は文章で出さず、読み上げ用の名前だけを付けています。
- `components/Jukebox.tsx`: 月ごとの盤をラックに並べます。ラベルの赤の濃さはその月の好き率です。盤をクリックするか下の月を選ぶと、アームが持ち上げて正面に向け、プレーヤーに置き、その月の曲目（そのとき付けた評価つき）が出ます。月が12より多いときは、選んだ月を含む12か月をラックに出します。
- 端末で「視差効果を減らす」（prefers-reduced-motion）がオンのときは、スクロール演出をやめ、曲目をクリックすると針がその溝へ移ります。WebGL が使えないブラウザでは曲目だけを出します。

## テスト

```sh
npm test          # 曲目の組み立て、針とラックの計算、画面の動き（jsdom）
npm run typecheck
npm run build
```

Spotify にログインしたあとは `/spotify` に戻ります（`MUSIC_TASTE_SPOTIFY_RETURN_PATH`、既定は `/spotify`）。ローカルで Spotify を試すときは、Spotify の Redirect URI に `http://127.0.0.1:3000/api/spotify/callback` を足し、`MUSIC_TASTE_SPOTIFY_REDIRECT_URI` を同じ値にします。
