# AI Music Taste Archaeology

**English** | [日本語](README.ja.md)

A personal web app for exploring your music taste through ratings, tags and data analysis.
Rate tracks as like, neutral or dislike, then look for patterns and changes over time.
The user interface is in Japanese.

## Features

- **Collect:** import saved, top and recently played tracks from Spotify, search Spotify or add tracks manually.
- **Rate:** listen to tracks while adding a verdict, an optional 1–5 star rating, subjective tags and comments. Gemini can suggest tags from what you wrote (optional).
- **Listen:** the home screen has one record a day with six automatically chosen tracks. Put the needle down to play them from the top.
- **Explore:** browse a monthly jukebox of your listening preferences.
- **Analyze:** see which tags go with the songs you like, and which artists you like most songs by.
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
| `docs/` | [Deployment guide](docs/deploy-vercel.md), [API reference](docs/api.md) and [initial design](docs/phase1-design.md) (in Japanese) |
| `vercel.json` | Routes the web app and API on the same Vercel domain |

## Running locally

Prerequisites: Python 3.12 or later, [uv](https://docs.astral.sh/uv/) and Node.js.

Start the API from the repository root:

```sh
cd backend
uv sync
MUSIC_TASTE_LOGIN_USERNAME=shim \
MUSIC_TASTE_LOGIN_PASSWORD_HASH="$(uv run music-taste hash-password)" \
MUSIC_TASTE_COOKIE_SECURE=false \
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
Configure the app with environment variables or `backend/.env`; see [backend/.env.example](backend/.env.example).
Spotify is optional; its Client ID and redirect URI are configured there. Never commit your `.env` file.

## Tests

Run these commands from the repository root:

```sh
(cd backend && uv run pytest && uv run ruff check . && uv run mypy src)
(cd web && npm test && npm run typecheck && npm run build)
```

## Deployment

See the [Vercel deployment guide](docs/deploy-vercel.md) for Postgres, Vercel and Spotify configuration.
