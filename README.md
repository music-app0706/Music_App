# Music_App

**SideStream**: tell it what music you like and what you're in the mood for,
and it makes a playlist of real tracks from artists you probably haven't heard.

## Setup

About 10 minutes the first time, most of it making the two API keys and
waiting for downloads.

### What you need

- [Docker Desktop](https://www.docker.com/products/docker-desktop/), running, for the API and database
- Node.js 22 or newer, for the website
- Python 3.14, only to run the tests or scripts outside Docker
- **If you already have Postgres installed** (Postgres.app, Homebrew, or a
  Linux or Windows install), check whether it's running: `lsof -i :5432` on
  Mac or Linux, `netstat -ano | findstr :5432` on Windows. If anything shows
  up, also do the "Another Postgres" step below. Otherwise the tests fail
  with `role "music" does not exist`.

### 1. Get the code

```bash
git clone https://github.com/music-app0706/Music_App.git
cd Music_App
```

### 2. Add your API keys (required)

```bash
cp server/.env.example server/.env
```

Open `server/.env` and fill in `LISTENBRAINZ_TOKEN` and `GEMINI_API_KEY`.
The file says where to get each one (both are free). Without them, making a
playlist fails with "The server is missing its ListenBrainz token". Never
commit `server/.env`.

### 3. Start the API and database

```bash
docker compose up --build
```

The database tables are created automatically. Check it's working at
http://localhost:8000/health, which should show `{"status":"ok"}`.

### 4. Start the website

In a second terminal, from the `Music_App` folder:

```bash
cd client
npm install
npm run dev
```

Open http://localhost:5173 and make a playlist. **The first ones after the
API starts can take a minute or more**, because nothing is cached yet. After
that, most take 10–20 seconds.

### Another Postgres on your computer

Two settings move our database to port 5433, so the two don't clash:

1. `cp .env.example .env`, then in `.env` uncomment the `POSTGRES_PORT` line
   and set it to `5433`.
2. In `server/.env`, uncomment the `DATABASE_URL` line and change `5432` to `5433`.

Then run `docker compose up -d` again. The API inside Docker isn't affected;
the second setting is for the tests and scripts you run yourself.

### Running the tests

The database tests need the database running (`docker compose up -d db` is
enough). Then:

```bash
cd server
python3.14 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

All tests should pass. If many fail with `role "music" does not exist`, see
"Another Postgres" above.

### If something goes wrong

- **The API won't start: `Can't locate revision identified by '...'`.** Your
  database has a migration from another branch that this branch doesn't
  have (it happens when switching branches). Simplest fix, which erases your
  local playlists: `docker compose down -v`, then `docker compose up --build`.
- **Start the database from scratch:** `docker compose down -v`, then
  `docker compose up --build`. This erases everything in your local database.
- **Changing a database table:** see `server/alembic/README`.
- **Changing an API endpoint:** afterwards, run `npm run api:update` in
  `client/` (with the API running) and commit the two changed files in
  `client/src/api/`. CI checks this. See `client/README.md`.
- **More on the website:** see `client/README.md`.
- **Deploying to the live server:** see `deploy/README.md`.

## Contributing

### Branch naming

Format: `type/short-description` — lowercase, words separated by hyphens.

| Type     | Use for                                          | Example                      |
| -------- | ------------------------------------------------ | ---------------------------- |
| `feat/`  | A new feature                                    | `feat/artist-resolution`     |
| `fix/`   | A bug fix                                        | `fix/musicbrainz-rate-limit` |
| `setup/` | Project setup and config                         | `setup/docker-compose`       |
| `test/`  | Adding or changing tests only                    | `test/playlist-rules`        |
| `docs/`  | README and documentation                         | `docs/contributing`          |
| `api/`   | OpenAPI schema changes (own PR, before the code) | `api/playlist-endpoint`      |

Rules:

- Never commit or push directly to `main`. All changes go through a pull request.
- One branch per task. Keep PRs small. Aim for one feature or fix each.
- Start every branch from an up-to-date `main`:
  ```bash
  git checkout main
  git pull
  git checkout -b feat/your-task
  ```

### Pull requests

- Every PR is reviewed by someone **outside** your workstream.
- Tests for a feature are written before the feature and must pass.
- "Done" means merged, deployed and tested.

### PR template

Copy this into your PR description:

```
## What
One or two sentences on what this PR does.

## Why
The task or problem it solves.

## How to test
```

cd server
pytest tests/test_artist_resolution.py

```

## Checklist
- [ ] Branch is named `type/short-description`
- [ ] Tests written and passing
- [ ] No secrets or `.env` committed
- [ ] OpenAPI schema updated (if the API changed)
```
