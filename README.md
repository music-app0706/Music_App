# Music_App

Tell the app what music you like and what you're in the mood for, and it
makes a playlist of real tracks from artists you probably haven't heard.

## Setup

### What you need

- [Docker Desktop](https://www.docker.com/products/docker-desktop/), to run the API and database
- Node.js 22 or newer, to run the website
- Python 3.14, only if you want to run the tests or scripts outside Docker

### 1. Add your API keys

```bash
cp server/.env.example server/.env
```

Then open `server/.env` and fill in `LISTENBRAINZ_TOKEN` and `GEMINI_API_KEY`.
The file says where to get each one. Never commit `server/.env`.

### 2. Start the API and database

```bash
docker compose up --build
```

The database tables are created automatically. Check it's working at
http://localhost:8000/health, which should show `{"status":"ok"}`.

### 3. Start the website

In a second terminal:

```bash
cd client
npm install
npm run dev
```

Open http://localhost:5173.

### Running the tests

```bash
cd server
python3.14 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

### If something goes wrong

- **"Port 5432 is already in use"**, or the API can't log in to the database:
  another Postgres (like Postgres.app) is using that port. Run
  `cp .env.example .env` and set `POSTGRES_PORT=5433` in `.env`.
- **Start the database from scratch:** `docker compose down -v`, then
  `docker compose up --build`. This erases everything in your local database.
- **Changing a database table:** see `server/alembic/README`.
- **More on the website:** see `client/README.md`.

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
