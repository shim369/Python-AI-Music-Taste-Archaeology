# Web（Next.js）

ホームのターンテーブル画面とログイン画面です。データは FastAPI（`src/music_taste/api`）から取ります。

## ローカルで動かす

```sh
# 1. API（リポジトリのルートで）
MUSIC_TASTE_LOGIN_USERNAME=shim \
MUSIC_TASTE_LOGIN_PASSWORD_HASH="$(uv run music-taste hash-password)" \
MUSIC_TASTE_COOKIE_SECURE=false \
uv run uvicorn music_taste.api.main:app --port 8000

# 2. 画面（web/ で）
npm install
npm run dev   # http://localhost:3000
```

`next dev` は `/api` を `http://127.0.0.1:8000` に転送するので、ブラウザからは同じ場所に見え、ログインの Cookie もそのまま使えます。転送先は `API_ORIGIN` で変えられます。Vercel では同じドメインに置くので転送はしません（ステップ5）。

## しくみ

- `lib/tracklist.ts`: 分析レポートからレコードの曲目を作ります。SIDE A は今の好み（好き率、いちばん効いているタグ、いちばん好き率の高い月、評価待ち）、SIDE B は変化（最初と最近の好き率の差、いちばん好き率の高いアーティスト）です。データが足りない項目は出しません。
- `components/Turntable.tsx`: react-three-fiber の3Dプレーヤーです。スクロールの進み具合を ref で受け取り、毎フレーム盤の回転・針の位置・カメラを動かします。
- `components/TurntableHome.tsx`: GSAP ScrollTrigger でスクロールを針の位置に変えます。最初の12%で真上の視点から傾き、針が落ちます。残りを曲目の数で等分し、針が進むたびに次の曲目のカードが出ます。曲目をクリックすると、その位置までスクロールします。
- 端末で「視差効果を減らす」（prefers-reduced-motion）がオンのときは、スクロール演出をやめ、曲目をクリックすると針がその溝へ移ります。WebGL が使えないブラウザでは曲目だけを出します。

## テスト

```sh
npm test          # 曲目の組み立て、針の位置の計算、画面の動き（jsdom）
npm run typecheck
npm run build
```
