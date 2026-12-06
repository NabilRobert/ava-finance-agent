# Deploying Ava

Ava, its Telegram bot and its web app run on one server with Docker
(`ops/deploy/compose.prod.yaml`): Postgres with pgvector (D27), Ava's API, the
bot, the web back end, and the pipeline's scheduler (Dagster's daemon, D7). Arthur runs the server steps; nothing here names the
server. `ava.example.com` stands for the web app's real name.

## What is reachable

| Part | Reachable from | How |
|---|---|---|
| Web app | the internet, HTTPS only | the server's Caddy → `127.0.0.1:8080` |
| Bot | nowhere | it connects out to Telegram (polling) |
| Ava's API | the compose network only | `http://ava:8000` |
| Postgres | the compose network only | `db:5432`, one login per job |
| Pipeline | nowhere | Dagster's daemon, no web UI; it reads Ava's metadata with the read-only login |

## First deploy

1. **A name for the web app.** Point `ava.example.com` at the server, then tell
   @BotFather `/setdomain` with the same name, so Telegram's login works there.
2. **The code.** Clone the repo on the server, then work in `ops/deploy/`.
3. **The secrets.** Copy `env.example` to `.env`, `chmod 600 .env`, and fill
   it in by hand: each secret from `openssl rand -base64 32`, each database
   password from `openssl rand -hex 24` (it goes inside a URL). Never paste a
   secret into a chat or a commit.
4. **Start it.**

   ```bash
   docker compose -f compose.prod.yaml up -d --build
   ```

   ```bash
   docker compose -f compose.prod.yaml ps
   ```

   `migrate` should show "exited (0)"; the rest "running". Check memory with
   `docker stats --no-stream` against the caps in the compose file.
5. **The help pages** (once, about $0.00002):

   ```bash
   docker compose -f compose.prod.yaml run --rm ava ava index-help
   ```

6. **HTTPS.** Add `Caddyfile.example`'s block to the server's Caddy (after
   looking at an existing site's block, so it matches how Caddy runs there),
   run `caddy validate`, then reload Caddy; don't restart it.
7. **Let yourself in.** Open `https://ava.example.com`, sign in with Telegram,
   and approve yourself on the Admin tab: the admin's own account starts as
   pending too. Then message the bot.

## Monitoring

Ava, the bot and the web back end send traces and heartbeats to
agent-observability's viewer, and the pipeline's watcher alerts the admin on
Telegram when one goes quiet or starts failing. Set both addresses in `.env`:
`OTEL_EXPORTER_OTLP_ENDPOINT` (where spans go, the viewer's port 4318) and
`AVA_TRACES_QUERY_URL` (where the watcher reads them back). Left empty, nothing
is sent and the watcher skips. Also set `AVA_OWNER_PSEUDONYM_KEY`: it keys the
owner pseudonyms in the marts, and the local default must never reach real data.

## Every day

- **Deletions** whose 3-day grace period is over are purged, at most two people
  a day, with one Telegram alert to the admin for each (D38, rule 8). It runs
  with the owner's login (`AVA_MIGRATOR_DATABASE_URL`), since Ava's own login
  can't delete a person, and needs `TELEGRAM_BOT_TOKEN` and
  `AVA_ADMIN_TELEGRAM_ID` for the alerts:

  ```bash
  docker compose -f compose.prod.yaml run --rm ava ava purge-deletions
  ```

- **The purge** drops drafts older than a week, idempotency keys older than a
  month, and expired sign-in links, invites and cached answers (D38, rule 7),
  also with the owner's login:

  ```bash
  docker compose -f compose.prod.yaml run --rm ava ava purge
  ```

  Run both daily, from cron or a systemd timer.
- **Backups**: the database and the files volume belong together (D18).
  Restoring files without the database leaves rows without files; files of a
  deleted owner stay unreadable, since their key is gone.

  ```bash
  docker compose -f compose.prod.yaml exec -T db pg_dump -U postgres -Fc ava > ava-$(date +%F).dump
  ```

  ```bash
  docker run --rm -v ava_ava-files:/files:ro -v "$PWD":/out alpine tar czf /out/ava-files-$(date +%F).tgz -C /files .
  ```

  Keep the dumps off the server and out of the repo (`*.dump` is ignored).

## Updating

```bash
git pull && docker compose -f compose.prod.yaml up -d --build
```

`migrate` runs again first; the services start only when it succeeds.

## When something is wrong

- **The web app says Ava can't be reached:** `docker compose -f
  compose.prod.yaml logs ava`. The web back end answers 503 while Ava is down.
- **Telegram login is refused:** the domain set with @BotFather must be the
  page's own name, and the server's clock must be right (logins older than an
  hour are refused). Meanwhile, `/web` in the bot sends a sign-in link that
  needs no domain; set `AVA_WEB_URL` to the web app's address.
- **Nobody hears about newcomers:** `AVA_ADMIN_TELEGRAM_ID` in `.env`, and the
  admin must have started the bot once (Telegram lets a bot message only
  people who did).
