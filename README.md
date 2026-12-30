# AI Music Taste Archaeology

**English** | [日本語](README.ja.md)

A personal web app for exploring your music taste through ratings, tags and data analysis.
Rate tracks as like, neutral or dislike, then look for patterns and changes over time.
The user interface is in Japanese.

![The home screen: today's record on a 3D turntable, with the needle down on the first of six songs](docs/screenshots/home.jpg)

| Next to listen | Monthly jukebox |
| --- | --- |
| ![The next song with its sleeve, stations made from tags, and the songs that follow](docs/screenshots/listen.jpg) | ![A jukebox with a button for each month, and the name Gemini gave to this layer of taste](docs/screenshots/months.jpg) |

| Taste analysis | Rating and tagging |
| --- | --- |
| ![Tags that go with liked songs, a hypothesis the ratings refuted, and a reworked one](docs/screenshots/analysis.jpg) | ![Rating a song, with tags suggested by Gemini from the comment](docs/screenshots/queue.jpg) |

Recorded locally with real songs in Spotify's embedded player. The ratings, tags and comments are made up. Song details and cover art are from Spotify and belong to their respective owners.

## Features

- **Collect:** import saved, top and recently played tracks from Spotify, search Spotify or add tracks manually.
- **Rate:** listen to tracks while adding a verdict, an optional 1–5 star rating, subjective tags and comments. Gemini can suggest tags from what you wrote (optional).
- **Listen:** the home screen has one record a day with six automatically chosen tracks. Put the needle down to play them from the top.
- **Explore:** browse a monthly jukebox of your listening preferences. Gemini can name the layers of your taste over time (optional).
- **Analyze:** see which tags go with the songs you like. Hypotheses that your ratings refute can be reworked with Gemini (optional).
- **Next to listen:** An endless queue that works from zero ratings. It finds tracks outside your library by searching Spotify for artists you like, for guests on tracks you know and for artists you have not rated yet, and it adapts as you press the heart or skip. Your tags are stations, and Gemini can suggest more from your own tag names and rating totals.
- **Playlists:** create Spotify playlists from selected star ratings, choose their visibility, and browse and play your playlists.
- **Manage:** filter and edit the library, merge tags, export CSV and disconnect Spotify.

### Spotify playback and playlists

Playback uses Spotify's embedded player. On the home screen, scrolling puts the needle on the record and plays the song at the top of the list; the next one follows when it ends or when you press the next button.
Browsers allow sound only after a click, tap or key press on the page (scrolling does not count). Until then the needle stops just above the record and a play button appears on it; one click anywhere lowers the needle and starts the music. In desktop Chrome, setting Sound to Allow in the site settings makes this click unnecessary. Safari and similar browsers may need a press on the embedded player's own button.
Whether full tracks or previews are available depends on factors such as your Spotify login in the browser.
Tracks without a Spotify ID cannot be played.

Listing and creating playlists requires additional Spotify permissions. If you connected before the playlist feature was added, reconnect from the Spotify page without deleting your data.
Tracks without a star rating or a Spotify link are excluded when creating a playlist.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js, React, TypeScript, three.js via react-three-fiber, GSAP |
| Backend | Python 3.12+, FastAPI, SQLAlchemy, Alembic |
| Database | SQLite locally; Postgres for hosted deployments |
| Integrations | Spotify Web API and embedded player, Gemini API (optional) |
| Hosting | Vercel services for the Next.js frontend and Python API |
| Tests | pytest, Ruff, mypy, Vitest, TypeScript and Next.js build |

## Directory structure

| Path | Contents |
|---|---|
| `web/` | Next.js screens, including the turntable, jukebox, library, analysis and Spotify pages |
| `backend/` | FastAPI routes, database, Spotify integration, login and analysis |
| `docs/` | [API reference](docs/api.md) and [initial design](docs/phase1-design.md) (in Japanese) |
| `vercel.json` | Routes the web app and API on the same Vercel domain |

## Running locally

Prerequisites: Python 3.12 or later, [uv](https://docs.astral.sh/uv/) and Node.js.

Start the API from the repository root:

```sh
cd backend
uv sync
[ -f .env ] || cp .env.example .env
uv run music-taste hash-password   # put the result and a username in .env before going on
uv run uvicorn music_taste.api.main:app --port 8000
```

In another terminal, start the frontend from the repository root:

```sh
cd web
npm install
npm run dev
```

Open <http://localhost:3000>. With the development server, `127.0.0.1:3000` can prevent controls such as the login button from working.
The local SQLite database is stored in `backend/data/app.db`; tables are created on first run.
Configure the app with environment variables or `backend/.env`; only the login username and password hash are required. See [backend/.env.example](backend/.env.example) for the rest.
Spotify is optional; its Client ID and redirect URI are configured there. Never commit your `.env` file.
With the Vercel CLI, `vercel dev` in the root runs both services with the production routing.

## Tests

Run these commands from the repository root:

```sh
(cd backend && uv run pytest && uv run ruff check . && uv run mypy src)
(cd web && npm test && npm run typecheck && npm run build)
```

To test against Postgres as well, run the following. Without the variable the tests use SQLite and skip the Postgres-only ones.
The tables of that database are dropped on every run, so never point it at production.

```sh
docker compose up -d
cd backend
MUSIC_TASTE_TEST_POSTGRES_URL=postgresql://postgres:postgres@127.0.0.1:5432/music_test uv run pytest
```

## Deploying to Vercel

The frontend (`web/`) and the API (`backend/`) live in one Vercel project. Vercel Services (beta) sends `/api/...` to FastAPI and everything else to Next.js on the same domain.

| Item | Details |
|---|---|
| Configuration | `vercel.json` in the root: the `web` and `api` services, routing and function region |
| API entry point | `app` in `backend/main.py`, run as a Python function for up to 60 seconds |
| Region | Singapore (`sin1`). Keep it close to the database |
| Python version and dependencies | `backend/.python-version`, `backend/pyproject.toml`, `backend/uv.lock` |
| Migrations | `music-taste migrate --hosted` runs during the API build of a production deployment. Previews skip it, and without a database it warns and skips |
| Database | Postgres. Vercel functions do not keep files, so SQLite cannot be used. Until a database is connected the API returns 503 and the login page says so |

### 1. Create a Postgres database

Connect Neon or another Postgres from Storage in the Vercel project; this sets `DATABASE_URL`. Any other Postgres works too if you set `DATABASE_URL` yourself.

### 2. Create the secrets

```sh
cd backend
uv sync
openssl rand -base64 48            # MUSIC_TASTE_SECRET_KEY
uv run music-taste hash-password   # MUSIC_TASTE_LOGIN_PASSWORD_HASH (asks for the password twice)
```

### 3. Create the Vercel project

Import this repository with New Project. Leave the root directory and the framework preset as they are; `vercel.json` defines the `web` and `api` services.
The first deployment runs before a database is connected, so its build log warns `skipped database migrations`.

### 4. Set the environment variables

Add them under Settings → Environment Variables. Every option is described in [backend/.env.example](backend/.env.example).

| Variable | Value |
|---|---|
| `DATABASE_URL` | Postgres connection string, set by the Neon integration. `MUSIC_TASTE_DATABASE_URL` also works |
| `MUSIC_TASTE_SECRET_KEY` | The random value from step 2. Encrypts the Spotify token; changing it means signing in to Spotify again |
| `MUSIC_TASTE_LOGIN_USERNAME` | Your login name |
| `MUSIC_TASTE_LOGIN_PASSWORD_HASH` | The hash from step 2, never the password itself |
| `MUSIC_TASTE_SPOTIFY_CLIENT_ID` | Client ID of your Spotify app |
| `MUSIC_TASTE_SPOTIFY_REDIRECT_URI` | `https://<your Vercel domain>/api/spotify/callback` |
| `MUSIC_TASTE_GEMINI_API_KEY` (optional) | API key from [Google AI Studio](https://aistudio.google.com/). Used on the server only |
| `MUSIC_TASTE_GEMINI_MODEL` (optional) | Gemini model name, for example `gemini-3.5-flash-lite` |

Without the two Gemini variables, everything except tag suggestions, hypotheses and layer names works. On the free tier, Google uses what is sent to improve its products: your tag names, rating totals and, when you ask for tag suggestions, your comment.

Preview deployments do not run migrations, because a migration can delete data and a preview may be connected to the production database. The API build tells them apart by `VERCEL_ENV` and fails without it; turn on "Automatically expose System Environment Variables" if that happens. A preview can still write to the database it is connected to, so set `DATABASE_URL` for Production only to keep it away from production data. Previews then report that no database is connected.

Then redeploy the latest deployment. The build log says `database is at the latest revision` once the migrations are done.

### 5. Register the Spotify redirect URI

In the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard), add the same URL as `MUSIC_TASTE_SPOTIFY_REDIRECT_URI` to the app's redirect URIs. For local use, also add `http://127.0.0.1:3000/api/spotify/callback`.

### 6. Move local data (optional)

```sh
cd backend
uv run music-taste copy-db --source sqlite:///data/app.db --target "<production DATABASE_URL>"
```

- Both databases must be on the latest migration, and the target must be empty.
- Tracks, ratings, rating history, tags, analyses and hypotheses are copied. The Spotify token is not, so sign in again at `/spotify`; the names of songs from Spotify are then read again.

### 7. Check that it works

Open the deployment, log in, and check that the home screen and library show your data and that the Spotify login at `/spotify` returns to the app.

## How login works

- There is a single user. `POST /api/auth/login` sets an HttpOnly, Secure, SameSite=Lax cookie.
- The database stores only a hash of each session. Sessions end at logout, or after 14 days by default.
- Five failures within 15 minutes block logins for a while.
- Every API route except `/api/auth/...` and `/api/health` requires a login.

## License

[MIT License](LICENSE)
