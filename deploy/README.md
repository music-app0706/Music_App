# Deploying SideStream

How to run SideStream on the live server. For your own computer, see the
main README instead.

## What runs

Three Docker containers, started by `deploy/docker-compose.yml`:

| Container | What it does | Open to the internet? |
|---|---|---|
| `web` | Caddy: serves the website, gets the HTTPS certificate, forwards `/api/...` to the API | Yes, ports 80 and 443 |
| `api` | The FastAPI backend | No, only `web` can reach it |
| `db` | Postgres, where playlists and ratings are saved | No, only `api` can reach it |

Settings live in two files that are **only on the server, never in git**:
- `deploy/.env`: the domain and the database password
- `server/.env`: the API keys

## First time

Do the AWS steps first (Lightsail server with Docker, static IP, firewall
open on 22/80/443, and the domain's A record pointing at the static IP).

1. Log in to the server and get the code:
   ```
   ssh ubuntu@YOUR_STATIC_IP
   git clone https://github.com/music-app0706/Music_App.git
   cd Music_App
   ```
2. Settings for the server:
   ```
   cp deploy/.env.example deploy/.env
   nano deploy/.env
   ```
   Set `DOMAIN` to the domain (no `https://`), and `POSTGRES_PASSWORD` to
   the output of `openssl rand -hex 24`.
3. API keys:
   ```
   cp server/.env.example server/.env
   nano server/.env
   chmod 600 deploy/.env server/.env
   ```
   Fill in `LISTENBRAINZ_TOKEN` and `GEMINI_API_KEY`. Optional:
   `PLAYLISTS_PER_HOUR=20` (the default) to change how many playlists one
   visitor can make per hour.
4. Start everything:
   ```
   docker compose -f deploy/docker-compose.yml up -d --build
   ```
   The first build takes a few minutes. Caddy then gets the HTTPS
   certificate by itself, usually within a minute.
5. Check it: open `https://YOUR_DOMAIN/api/health`. It should show
   `{"status":"ok"}`. Then open `https://YOUR_DOMAIN` and make a playlist.

## Updating to the latest code

```
cd Music_App
git pull
docker compose -f deploy/docker-compose.yml up -d --build
docker image prune -f        # delete old images to save disk space
```

Database changes (migrations) run by themselves when the API starts.

## Everyday commands

Run these from the `Music_App` folder:

```
docker compose -f deploy/docker-compose.yml ps             # what's running
docker compose -f deploy/docker-compose.yml logs -f api    # API logs (Ctrl+C to stop)
docker compose -f deploy/docker-compose.yml logs -f web    # Caddy logs
docker compose -f deploy/docker-compose.yml restart api    # restart the API
docker compose -f deploy/docker-compose.yml down           # stop (data is kept)
```

Tip: `alias sp='docker compose -f ~/Music_App/deploy/docker-compose.yml'`
in `~/.bashrc` lets you type `sp ps`, `sp logs -f api` and so on.

## If something goes wrong

- **HTTPS doesn't work / certificate errors in the `web` logs.** Check
  that the domain's A record points at the static IP (`dig +short
  YOUR_DOMAIN`), and that ports 80 and 443 are open in the Lightsail
  firewall. Caddy keeps retrying, so it fixes itself once those are right.
- **The site loads but making a playlist fails.** Look at
  `logs api`. A 503 about a missing token or key means `server/.env` is
  missing that key. Restart the API after fixing it.
- **"502 Bad Gateway".** The API isn't running. Check `ps` and `logs api`.
- **Changing the database password.** Postgres only reads
  `POSTGRES_PASSWORD` the first time the database is created. Changing it
  in `deploy/.env` later stops the API logging in. Change it in Postgres
  too:
  `docker compose -f deploy/docker-compose.yml exec db psql -U music -d music_app -c "ALTER USER music PASSWORD 'new-password';"`

## Try it on your own computer

You can run this exact setup locally before deploying:

1. Stop the normal dev setup (`docker compose down`), since this one uses ports 80 and 443.
2. Make `deploy/.env` with `DOMAIN=localhost` and any password.
3. Run `docker compose -f deploy/docker-compose.yml up -d --build`.
4. Open https://localhost. Your browser warns about the certificate,
   because Caddy makes its own for localhost. That's expected; continue.

## Not done yet

- Nightly database backups to S3 (#57). These come once the backup bucket
  exists.
- `www.YOUR_DOMAIN`: see the comment at the end of `deploy/Caddyfile`.
