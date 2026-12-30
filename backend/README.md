# backend（FastAPI）

音楽の好みのデータ（曲・評価・タグ・分析）と Spotify 連携、ログインを受け持つ API です。
画面は `../web/` の Next.js です。全体の説明はリポジトリの [README](../README.md) を見てください。

```sh
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy src
uv run music-taste --help   # migrate / copy-db / hash-password
```

- `main.py`: Vercel が読むエントリーポイント（`main:app`）。
- `src/music_taste/api/`: API のルート。一覧は [docs/api.md](../docs/api.md)。
- `migrations/`: Alembic のマイグレーション。Vercel では、本番のデプロイのビルドで `music-taste migrate --hosted` が走ります（プレビューと、DB がまだないときは飛ばします）。
