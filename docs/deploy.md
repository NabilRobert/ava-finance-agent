# Deploying Yosan

Yosan, its Telegram bot and its web app run on one server with Docker
(`ops/deploy/compose.prod.yaml`): Postgres with pgvector (D27), Yosan's API, the
bot, the web back end, WhatsApp behind WAHA (off until its number is linked), and the
pipeline (Dagster's code server and daemon, D7). Arthur runs the server steps; nothing here names the
server. `ava.example.com` stands for the web app's real name.

## What is reachable

| Part | Reachable from | How |
|---|---|---|
| Web app | the internet, HTTPS only | the server's Caddy → `AVA_WEB_PUBLISH` (`127.0.0.1:8080`, or the Docker bridge's address when Caddy runs in a container) |
| Bot | nowhere | it connects out to Telegram (polling) |
| WAHA | loopback only, while WhatsApp is on | `AVA_WAHA_PUBLISH` (`127.0.0.1:3010`), for linking over an SSH tunnel; it connects out to WhatsApp |
| WhatsApp service | the compose network only | `http://whatsapp:8090/webhook`, called by WAHA alone, signed |
| SSH | the internet | the server's own `sshd`, outside compose; the backup pull's key may only read the backup folder ([backups](backups.md)) |
| Yosan's API | the compose network only | `http://ava:8000` |
| Postgres | the compose network only | `db:5432`, one login per job |
| Pipeline | nowhere | Dagster in two containers, no web UI: `pipeline-code` holds the code and runs the jobs, reading Yosan's metadata with the read-only login; `pipeline`, the daemon, reaches it on the compose network |

## First deploy

1. **A name for the web app.** Point `ava.example.com` at the server, then tell
   @BotFather `/setdomain` with the same name, so Telegram's login works there.
2. **The code.** Clone the repo on the server, then work in `ops/deploy/`.
3. **The secrets.** Copy `env.example` to `.env` and `owner.env.example` to
   `owner.env`, `chmod 600` both, and fill them in by hand: each secret from
   `openssl rand -base64 32`, each database password from `openssl rand -hex 24`
   (it goes inside a URL). The database passwords and the owner's login go only
   in `owner.env`, which only the database, `migrate` and `jobs` read: the app
   containers never hold a login that can delete people (D38). Never paste a
   secret into a chat or a commit. `AVA_OPERATOR_NAME` and `AVA_OPERATOR_CONTACT`
   aren't secrets but must be set: the agreement names them, and without them it
   can't be shown or accepted. Keep a copy of `AVA_MASTER_KEY` in a password
   manager: a restored backup can't be read without it (docs/backups.md).
4. **Start it.** The images come from CI (see "Updating"); `uname -m` must say `x86_64`,
   the platform CI builds for. On another platform, or before CI has published any, build
   them here instead with `up -d --build`.

   ```bash
   docker compose -f compose.prod.yaml pull && docker compose -f compose.prod.yaml up -d
   ```

   ```bash
   docker compose -f compose.prod.yaml ps
   ```

   `migrate` should show "exited (0)"; `ava` "running (healthy)" once its
   `GET /health` answers, and the bot and the web start only then; the rest
   "running". Check memory with `docker stats --no-stream` against the caps in
   the compose file.
5. **The help pages:** nothing to do. Until D124 this step ran `ava index-help` to embed
   them; the help tool now reads the pages whole, and the command is gone.

6. **HTTPS.** Add `Caddyfile.example`'s block to the server's Caddy (after
   looking at an existing site's block, so it matches how Caddy runs there; a Caddy
   in a container reaches the web app at `AVA_WEB_PUBLISH`, set to the Docker
   bridge's address and a free port before step 4),
   run `caddy validate`, then reload Caddy; don't restart it.
7. **Let yourself in.** Open `https://ava.example.com`, sign in with Telegram,
   and approve yourself on the Admin tab: the admin's own account starts as
   pending too. Then message the bot.
8. **The pipeline's schedules.** They start on their own; check that both say RUNNING:

   ```bash
   docker compose -f compose.prod.yaml exec pipeline dagster schedule list -w /app/ops/workspace.yaml
   ```

   The first hourly run comes at 5 past the next hour; `/app/data/warehouse.duckdb`
   appears once it has run.

## Monitoring

Yosan, the bot and the web back end send traces and heartbeats to
agent-observability's viewer, and the pipeline's watcher alerts the admin on
Telegram when one goes quiet or starts failing. Set both addresses in `.env`:
`OTEL_EXPORTER_OTLP_ENDPOINT` (where spans go, the viewer's port 4318) and
`AVA_TRACES_QUERY_URL` (where the watcher reads them back). Left empty, nothing
is sent and the watcher skips.

When those addresses name the viewer's container, every container that sends spans or
reads them must also be on the viewer's Docker network, which the server attaches with
its own overlay file (`-f compose.traces.yaml`, not in the repo). That means `ava`, `bot`,
`web` and `pipeline-code`, where the watcher runs since the pipeline was split (D7,
2026-12-08). A container missing from the overlay can't resolve the viewer's name, and the
watcher alerts "the trace viewer can't be read (ConnectError)". Also set `AVA_OWNER_PSEUDONYM_KEY`: it keys the
owner pseudonyms in the marts. It has no default: while it's unset or `CHANGE_ME` the
hourly run fails (and alerts) rather than build the marts with a key anyone could know.

## Every day

Two cron jobs on the server, both in `ops/backup/` and set up as in
[docs/backups.md](backups.md), and a daily pull of their output to Arthur's Mac
(`pull_backups.sh`, D44):

- **`backup_ava.sh`, nightly:** the database and the files volume, encrypted
  with `age` into the backup folder, keeping 7 nights (D38, rule 10; D44), then `ava purge`,
  which drops drafts older than a week, idempotency keys older than a month,
  expired sign-in links, invites and cached answers (rule 7), Ask
  messages older than 90 days (D37), and proofs of payment a year after their decision
  (D133), and deleted accounts' payment records ten years after the approval (D145).
- **`export_deletions.sh`, daily:** `ava purge-deletions` deletes the owners
  whose 3-day grace period is over, at most two a day, with one Telegram alert
  to the admin for each (rule 8), then, with `AVA_UNPAID_DELETION_ON=true`, at most two
  accounts unpaid for 30 days ([guide](guide/unpaid-deletion.md), D160); then the deletion list is merged into the backup folder, so
  a restore can't bring anyone back (rule 9).

Both run in the `jobs` service, the one app container with the owner's login
(`AVA_MIGRATOR_DATABASE_URL`, from `owner.env`), since Yosan's own login can't
delete a person; the alerts need `TELEGRAM_BOT_TOKEN` and
`AVA_ADMIN_TELEGRAM_ID`. `up` never starts it. To run one by hand:

```bash
docker compose -f compose.prod.yaml run --rm jobs ava purge-deletions
```

Only one `purge-deletions` runs at a time: a second one says so, deletes nothing and fails.

## Every 6 hours: prices (D53)

`ava fetch-prices` fetches the listed currencies, gold and silver, priced in rupiah and
yen, for Yosan v2's holdings. It uses Yosan's own login (`AVA_APP_DATABASE_URL`) and
needs no key: the sources are free and keyless. One crontab line, as the account that
runs Docker, in `ops/deploy`:

```text
35 */6 * * * cd /path/to/ava-pipeline/ops/deploy && docker compose -f compose.prod.yaml run --rm jobs ava fetch-prices
```

At 35 past, away from the hourly pipeline run at 5 past. Every fetch is kept; when both
sources of a half fail, the last prices stay and the admin gets one alert until a fetch
works again. It exits 1 then, so cron's mail shows it too.

After restoring a backup, always run `ava deletions-reapply` the same way, then again with
`--yes`, also when nobody came back (docs/backups.md, "Restoring for real").

## Updating

CI builds the images on every merge to main, once its checks pass (the `images` job in
`.github/workflows/ci.yml`), and publishes them to GitHub's registry:
`ghcr.io/nabilrobert/ava-app` and `ava-pipeline`, each tagged `main` and with its commit.
So the server only pulls. Wait for that merge's `images` job to finish (GitHub, Actions),
then:

```bash
git pull && docker compose -f compose.prod.yaml pull && docker compose -f compose.prod.yaml up -d
```

(Add `-f compose.traces.yaml` to both compose commands where the server uses the traces
overlay.) `git pull` still brings the compose file and the scripts in `ops/`. If CI hasn't
published, or the server must run code that isn't on main, `up -d --build` builds the
images here as before, under the same names.

The packages must be public for the server to pull without signing in. A package a
workflow publishes can start out private: after the first `images` run, open each one under
the GitHub profile's Packages tab, then Package settings, Change visibility, Public. The
code in them is the public repository's; secrets stay in the server's `.env`.

Once the deploy is checked, free the old images: each deploy leaves the previous ones
behind, and they filled the server's disk once (2026-12-17). Remove them by name, never
with `docker image prune -f`. On the server, `docker images -f dangling=true` also listed
images that still carry their commit tag, the rollback copies among them, so the step
avoids `prune` rather than risk them.

1. Note the disk use for the report: `df -h /` and `docker system df`.
2. List the published images with their tags:

   ```bash
   docker images ghcr.io/nabilrobert/ava-app
   docker images ghcr.io/nabilrobert/ava-pipeline
   ```

3. Keep `main` and the last two deployed commits' tags, for a rollback. With the
   operator's yes, remove the older ones by name, one tag at a time:

   ```bash
   docker image rm ghcr.io/nabilrobert/ava-app:<old-commit>
   docker image rm ghcr.io/nabilrobert/ava-pipeline:<old-commit>
   ```

   Docker refuses to remove an image a container still uses, which is the check you want.
4. With the operator's yes, clear the build cache, which `up -d --build` fills:
   `docker builder prune`.
5. Note the disk use again, and put both numbers in the deploy report.

**Since D124 (the release with migration 0075):** drop `ava index-help` from the deploy:
the command no longer exists, and the help pages need nothing after an update. An
`AVA_EMBEDDING_MODEL` or `AVA_EMBEDDING_BASE_URL` line left in the server's `.env` is
ignored, so it can be deleted at leisure. The `help_chunks` table and the `vector`
extension stay this release, unused, and go in a later migration.

`migrate` runs again first; the services start only when it succeeds. Every app
service, `jobs` included, runs the one `ava-app` image, so the nightly jobs always run the
deployed code. (Before that change `jobs` had its own image,
built once and never again; if an `ava-jobs` image is still there, `docker image rm
ava-jobs` frees its space.)

**Rolling back** to an older commit's images, with the operator's yes. Leave the database as
it is, once you've checked that the older code works with the newer migrations. A plain
`up -d` fails: the older `migrate` doesn't know the newer revision, and every service that
waits for it stays down. So start the services without it, and don't pull again, which would
bring the new images back:

```bash
docker tag ghcr.io/nabilrobert/ava-app:<old-commit> ghcr.io/nabilrobert/ava-app:main
docker tag ghcr.io/nabilrobert/ava-pipeline:<old-commit> ghcr.io/nabilrobert/ava-pipeline:main
docker compose -f compose.prod.yaml up -d --no-deps ava bot web whatsapp pipeline-code pipeline
```

The nightly `jobs`, the backup among them, wait for `migrate` too and fail until a fixed
version is deployed, so fix it the same day.

An uptime probe should ask `GET /api/ready`: it answers 200 only while the web back end
is up and Yosan answers its own `/health`, database included, and 503 otherwise. It isn't
traced. `GET /api/health` answers whenever the web back end is up, without asking Yosan;
compose's healthcheck uses Yosan's `/health` directly.

## Google Sheet

The sheet (D62) is off until the server has its own key: the web's Google Sheet page and
`/sheet` say it isn't available yet, and nothing calls Google. The key is a file, never
pasted into `.env` or a chat. Compose gives it to Yosan's API alone
(`compose.prod.yaml`, `secrets:`); the bot and the web never see it. Making the key and the
templates in Google Cloud is `docs/planning/assets-google-sheet-design.md`, section 5. The
server uses its own service account, not the one on a laptop.

1. **The key to the server**, from the Mac where it downloaded:
   ```bash
   scp <the key>.json <server>:<repo>/ops/deploy/secrets/google-sheets-key.json
   ```
   Then on the server, in `ops/deploy`:
   ```bash
   sudo chown 1000:1000 secrets/google-sheets-key.json && chmod 600 secrets/google-sheets-key.json
   git check-ignore -v secrets/google-sheets-key.json
   ```
   The app runs as uid 1000 in its container (`Dockerfile`), so the file must be that
   user's. `check-ignore` must name `.gitignore`. Delete the Mac's copy and empty the Bin.
2. **The templates:** each theme's template spreadsheet, a real Google Sheet (not an
   uploaded .xlsx), shared as **Viewer** with the server's service account. A template
   holds the logo and no values (`make_sheet_preview.py <theme> --template`): its tabs are
   copied into people's sheets, so any made-up row in it would show there.
   Since sheet 2.1 it has four tabs, in order: Ringkasan, Aset & Hutang, Catatan and Per
   bulan. A template still holding only the first two can't give a person their Catatan
   tabs: switching them on would pause that person's sheet. Add the two tabs to every
   theme's template (or import the new `--template` file) before deploying sheet 2.1.
3. **`.env`:** the lines under "The Google Sheet" in `env.example`, uncommented: the
   key's two paths and the four template ids.
4. **Start it:** `docker compose -f compose.prod.yaml up -d ava` (with
   `-f compose.traces.yaml` where the server uses it) recreates Yosan's API with the key.
5. **Check it:**
   - `docker compose -f compose.prod.yaml exec ava test -r /run/secrets/google-sheets-key && echo readable`;
   - `logs ava` has no errors;
   - the web's Google Sheet page shows its notice instead of "not available yet".

**Turning it off:** comment the lines out again and run step 4. Connected sheets stop
updating; nothing is deleted. **Rotating the key:** a new key through step 1, step 4, then
disable the old key in the console, wait a day and delete it.

## Turning on email sign-in

Email sign-in (D74) is off: with `EMAIL_SIGNIN_ON=false` the page shows only Telegram and
the /web link, and the email routes answer 404 (D82). Five settings in `.env`, all under
"Email sign-in" in `env.example`, turn it on, in this order. v8 and v9 cover email (D100):
signing up with one on the web, the welcome email, Cloudflare Turnstile, and the address
accepted as its own clause when someone adds one.

1. **Verify the sending domain in Resend:** add Yosan's sending domain (the account's last
   free domain slot) and the DNS records Resend lists, and wait until Resend says
   verified. The free plan sends 100 emails a day and 3,000 a month, shared with the
   account's other domains.
2. **Make the Turnstile widget** in Cloudflare's dashboard for the web's own hostname,
   and copy its site key and secret. Never the test pair from the laptop's `.env`
   (`1x0000…AA`): with `WEB_COOKIE_SECURE=true` the web refuses to start with it and says
   so in `logs web`.
3. **`.env`:** uncomment and fill `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`,
   `RESEND_API_KEY` and `AVA_EMAIL_FROM` (`Yosan <masuk@<the verified domain>>`). Leave
   `EMAIL_SIGNIN_ON=false`. Then `docker compose -f compose.prod.yaml up -d ava web`.
4. **Check a real inbox.** The web's routes are still off, so ask Yosan's API directly for
   the code that adds an email to your own account (looked up by your Telegram id). The
   sign-in code can't prove it: it answers "sent" for every address, and sends only to an
   email already on an account (D92). Nothing is saved until a code is typed back:
   ```bash
   docker compose -f compose.prod.yaml exec ava python -c 'import os, httpx; h={"X-Caller-Key": os.environ["AVA_CALLER_KEY"]}; a="http://127.0.0.1:8000"; me=httpx.get(a+"/v1/people/telegram/<your Telegram id>", headers=h).json()["user_id"]; print(httpx.post(a+f"/v1/people/{me}/email-code", json={"email": "<your address>", "accepted_notice_version": 1}, headers=h).text)'
   ```
   `"status":"sent"` and the email in the inbox (check spam) mean it works.
   `sending_paused` or a 503 means Resend refused or isn't set: `logs ava` names the
   reason, never the address. Fix it before going on.
5. **Switch it on:** `EMAIL_SIGNIN_ON=true`, then `up -d web`. Add your email on Account
   (the email row, its clause, then the code), sign out, and sign in with an email code
   once to see the whole path.

**Turning it off:** `EMAIL_SIGNIN_ON=false` and `up -d web`. The email routes answer 404
again; emails already added stay, and work again once it is back on. **Rotating the Resend key:** make a new one, put it in
`.env`, `up -d ava`, then revoke the old one in Resend.

## WhatsApp

WhatsApp (D69-D72) is off until Yosan's number is linked: the `waha` and `whatsapp`
services sit behind the `whatsapp` profile, the web shows no WhatsApp row, and `/web`
offers no button. WAHA connects out to WhatsApp only. Its port is on loopback
(`AVA_WAHA_PUBLISH`, `127.0.0.1:3010`), for linking over an SSH tunnel; the WhatsApp
service has no port, and only WAHA calls it. Use a SIM bought for Yosan, never a personal
number, and keep a second one ready (the ban plan, below).

1. **The folder for the linked account**, on the server in `ops/deploy`:
   ```bash
   mkdir -p waha-sessions && sudo chown 10001:10001 waha-sessions && chmod 700 waha-sessions
   git check-ignore -v waha-sessions/x
   ```
   It holds the WhatsApp login: never in git (`check-ignore` must name `.gitignore`) or a
   backup (the backup scripts read only the database and `/app/data/files`).
2. **`.env`:** the lines under "WhatsApp through WAHA" in `env.example`, uncommented and
   filled in. Make each key with `openssl rand -base64 32`; the hash WAHA holds is
   `sha512:` then `printf %s "$WAHA_API_KEY" | sha512sum | cut -d' ' -f1`.
3. **Start it:** `docker compose -f compose.prod.yaml up -d` starts `waha` and `whatsapp`
   with the profile on. `logs whatsapp` must not say "WAHA answers without an API key". The service waits up
   to 30 seconds for WAHA to listen, so a cold start doesn't crash it once.
4. **Link the number**, from the Mac, over a tunnel:
   ```bash
   ssh -L 3010:127.0.0.1:3010 <server>
   ```
   Copy `ops/waha/session.example.json` to the Mac's scratch folder, put
   `WAHA_WEBHOOK_HMAC_KEY` in place of `change-me`, and create the session with it
   (`POST http://127.0.0.1:3010/api/sessions`, header `X-Api-Key: <WAHA_API_KEY>`). Fetch the
   QR code (`GET /api/default/auth/qr`, same header), scan it from WhatsApp on Yosan's phone
   (Linked devices), then delete the copied file. The session's status turns WORKING. The
   file's `ignore` block keeps WAHA from storing groups, status and channels (below).
5. **Check it with a second phone** (each of these needs the linked number; none ran
   before it was linked):
   - "halo" from an unconnected phone gets the agreement's summary; `logs whatsapp` shows
     no `whatsapp_webhook_malformed` (the event shapes in `tests/support/whatsapp_fixtures.py` come
     from WAHA's docs, not a live session);
   - "setuju" opens an account (D89), and the admin's Telegram gets the newcomer notice
     with Block; then "hapus data", "ya" and "urungkan" delete and undo;
   - a code from the web's Account page, sent with the wa.me link, then "ya", connects; the
     row turns to Connected by itself;
   - `kopi 35rb`, then `ya`, saves; a captioned receipt photo, then `ya`, saves with the
     photo attached (WAHA's API download, with event downloads off);
   - `web` answers with a sign-in link; a question gets an answer;
   - `docker stats` after a few messages: WAHA under 768 MB, the service under 320 MB
     (WAHA used 414 MB before a number was linked; the service's cap is a first guess).
6. **Watch it:** add `ava-whatsapp` to `AVA_WATCHED_SERVICES`, so its heartbeat going quiet
   alerts like Yosan's and the bot's.

**The ban plan.** WhatsApp can disable the number at any time. A FAILED, STOPPED or
SCAN_QR_CODE session alerts the admin (linking in step 4 sends one such alert, expected) on
Telegram (once per status every 4 hours), and the heartbeat stops. Telegram and the web keep
working, but people who signed up in the WhatsApp chat (D89) have no other way in, and Yosan
can't tell them a new number: it never writes first, and they gave no email. Their accounts
stay. Put the spare number wherever people found Yosan's. Then: check the phone; if the number is banned, link the
spare SIM through step 4, change `AVA_WHATSAPP_NUMBER`, and run step 3. Connections are
keyed on each person's LID, which doesn't depend on Yosan's number, so they should carry
over: check with one person, who connects again with a new code if not. A chat sign-up has
no code to make, so check that one is recognised on the spare number too. **The drill**,
once before people use it: log Yosan's phone out of Linked devices and check the alert
arrives. More strangers mean more replies, but they share half of WhatsApp's 20 a minute
(D70), so the pace the drill assumes doesn't change.

**Turning it off:** comment out `COMPOSE_PROFILES` and `AVA_WHATSAPP_NUMBER`, then
`docker compose -f compose.prod.yaml up -d --remove-orphans`. Connections stay in the
database; nothing is deleted.

### Store direct chats only (once, on the session linked before this)

GOWS saves every message it hears in `waha-sessions/` unless that kind of chat is ignored
(WAHA's docs, "Sessions → Ignore": ignored chats are not saved to its database, GOWS and
NOWEB). Without it, a group someone adds Yosan's number to is stored whole. The store
itself stays on: "ya" fetches a waiting photo from it (`waha.py: download_media`, D69). So
direct chats stay stored, and `waha-sessions/` stays owner-only (`chmod 700`) and out of
every backup. Our webhook drops groups, status and channels too (`waha.py`), as a second
line.

The keys (`config.ignore.status`, `.groups`, `.channels`, booleans) are WAHA's
`IgnoreConfig` at the pinned release, 2026.10.1 (`src/structures/sessions.dto.ts`); the
option exists since 2025.8.3. A session linked with an older `session.example.json`
lacks the block, so add it once, **on the server, in `ops/deploy`** (WAHA answers on
`127.0.0.1:3010` there; no tunnel). The config is built from the repo's example and the
server's own `.env`, keys read by name and never printed: WAHA's GET may mask the hmac
key, and a PUT of a wrong key fails every webhook's signature check, so the chat goes
silent.

1. **Size before** (the size only, never the content): `sudo du -sh waha-sessions`.
2. **Load the helpers** (they print no key):
   ```bash
   umask 077
   env_value() { grep -m1 "^$1=" .env | cut -d= -f2- | tr -d "\"'"; }
   waha_body() {  # the whole session config; "without" leaves out the ignore block
     python3 - "$1" <<'PY'
   import json, pathlib, sys
   env = dict(line.split("=", 1) for line in pathlib.Path(".env").read_text().splitlines()
              if "=" in line and not line.lstrip().startswith("#"))
   session = json.loads(pathlib.Path("../waha/session.example.json").read_text())
   session["config"]["webhooks"][0]["hmac"]["key"] = env["WAHA_WEBHOOK_HMAC_KEY"].strip("\"'")
   if sys.argv[1] == "without":
       del session["config"]["ignore"]
   print(json.dumps(session))
   PY
   }
   waha_check() {  # status, ignore block, webhook url and events, and whether the key is right
     curl -sS -H "X-Api-Key: $(env_value WAHA_API_KEY)" http://127.0.0.1:3010/api/sessions/default |
       python3 -c '
   import json, pathlib, sys
   env = dict(l.split("=", 1) for l in pathlib.Path(".env").read_text().splitlines()
              if "=" in l and not l.lstrip().startswith("#"))
   s = json.load(sys.stdin); c = s.get("config") or {}
   print("status:", s.get("status")); print("ignore:", c.get("ignore"))
   for w in c.get("webhooks", []):
       key = (w.get("hmac") or {}).get("key")
       right = key == env["WAHA_WEBHOOK_HMAC_KEY"].strip("\"\x27")
       print("webhook:", w.get("url"), w.get("events"), "hmac right:", right)'
   }
   waha_put() {
     waha_body "$1" | curl -sS -o /dev/null -w '%{http_code}\n' -X PUT \
       -H "X-Api-Key: $(env_value WAHA_API_KEY)" -H 'Content-Type: application/json' \
       --data @- http://127.0.0.1:3010/api/sessions/default
   }
   ```
3. **Before:** `waha_check` (note it in the deploy report; "hmac right" may say False
   only because WAHA masks it).
4. **Apply:** `waha_put with` answers 200 or 201. It restarts the session: WAHA stops a
   running session and starts it with the new config, so the ban watch may alert STOPPED
   once (expected). It keeps the login, so no QR code.
5. **Check:** run `waha_check` until `status: WORKING` (a minute at most). It must show
   `ignore: {'status': True, 'groups': True, 'channels': True}` (the keys WAHA kept, read
   back from its own config, so the pinned image's names are checked here) and the webhook
   `http://whatsapp:8090/webhook ['message', 'session.status']`. Then "bantuan" from the
   operator's phone gets the help list, and `logs whatsapp` shows no signature failures.
   Then a message in a test group the number is in: `sudo du -sh waha-sessions` should
   not grow, and the service logs nothing for it.
6. **Rollback**, if it isn't WORKING, asks for a QR code (SCAN_QR_CODE: don't scan), or
   "bantuan" gets no reply: `waha_put without`, then step 5's checks again, and report.
   It is built the same way, so it can't carry a masked key either.

**Each deploy after that:** `sudo du -sh waha-sessions` and note the size in the deploy
report. It grows with direct chats only; a jump would mean the block was lost.

### After each deploy: check the startup re-key counts

Some people are still kept as `<number>@c.us`, from before a chat needed a LID to sign up
or connect (bug 125, D71). Each time the WhatsApp service starts, once WAHA's session is
WORKING, it re-keys them in the background (`src/whatsapp/startup_rekey.py`): a row moves
onto the LID WAHA names for its number now. Replies don't wait for it. To spare the number,
it asks WAHA about one number every 3 seconds, at most 30 per start (never-asked rows
first), and a number WAHA answered for is asked again only a day later. After a deploy,
check its one line:

```bash
docker compose -f compose.prod.yaml logs whatsapp | grep whatsapp_startup_rekey
```

`whatsapp_startup_rekey rekeyed=… no_lid=… taken=… shared_lid=… lookup_failed=…` is counts only,
never a number, LID or name:
- `rekeyed`: moved onto their LID;
- `no_lid`: WAHA knows no LID for the number yet: left, asked again a day later;
- `taken`: the number's LID or phone is another account's: left and flagged (below);
- `shared_lid`: WAHA named one LID for two numbers, which can't both be it: both left;
- `lookup_failed`: WAHA didn't answer, or answered with something that isn't a LID: check
  `docker compose -f compose.prod.yaml logs waha`; the next start asks again.

No line at all means no row was due. `whatsapp_startup_rekey_skipped` means WAHA's session
wasn't WORKING within 10 minutes; `whatsapp_startup_rekey_failed error_type=…` means the run
failed, and the next start tries again. Neither stops replies.

To see what a run would do without changing anything (the same counts, for every row rather
than the ones due, from the server's shell, with WhatsApp running so WAHA answers on the
compose network):

```bash
docker compose -f compose.prod.yaml run --rm ava ava whatsapp-rekey-numbers
```

`--yes` makes that run real, which the service's start already does (it flags nothing). The
command reads `WAHA_API_KEY` from `.env`; `WAHA_URL` defaults to `http://waha:3000`.

#### A flagged row

A `taken` row is never dropped by itself. The admin gets one Telegram alert per row, naming
the row's Yosan id and the other account's (`row -> other`), and Ava logs
`whatsapp_number_row_blocked user_id=… blocking_user_id=…`. Until it's settled nothing
breaks: the LID reaches only the other account. To settle it, look both ids up on the admin
pages:
- **The old account has no other way in (no Telegram, no email) and the other opened
  recently in the chat:** most likely one person whose LID reached Yosan before its phone
  did, so "setuju" opened a second account (D71). Ask them in the chat which account to keep.
- **Otherwise:** most likely a recycled number. The old row only lets the number reach the
  old account; its owner can still use Telegram or the web.

There is no merge tool yet; any change to the rows is made by hand with the owner's
database login.

### Profile text

Yosan's WhatsApp Business profile carries a short command list, set by hand on the phone
(Settings → Business tools → Profile). WhatsApp has no command autocomplete, so this is
where a newcomer first sees what to type. **Update it, here and on the phone, whenever a
word in `src/whatsapp/words.py` changes.** `tests/whatsapp/test_whatsapp_profile_text.py`
checks that every word it names is a real Indonesian word there and that both texts fit
WhatsApp's limits (About 139 characters, Description 512).

About:

```text
Yosan: buku catatan uang yang kamu isi lewat chat. Catat pengeluaran, tanya ke mana uangmu pergi. Dibuat oleh Nabil Robert.
```

Description:

```text
Yosan adalah buku catatan uang yang kamu isi lewat chat, di WhatsApp, Telegram atau web. Dibuat oleh Nabil Robert (nabilrobert.my.id).
• Catat: kopi 35rb, atau kirim foto struk
• Draf: ya = simpan · ubah = edit · batal
• Tanya: berapa belanja makan bulan ini?
• topik baru = mulai pertanyaan dari awal
• web = masuk ke aplikasi web
• lapor = laporkan masalah
• bantuan = semua perintah
Datamu tetap milikmu: hapus data kapan saja.
Sudah punya akun? Kirim HUBUNGKAN <kode> dari halaman Akun.
```

The wording matches the web's "What is Yosan" block (`WhatYosanIs`) and `web/src/lib/maker.ts`.

Words it names: `ya`, `ubah`, `batal`, `topik baru`, `web`, `lapor`, `bantuan`,
`hapus data`, `hubungkan`.

## Plans

Plans start on one day, `AVA_PLANS_START_ON=2027-01-15` in `.env`, read by Yosan's API, the
web and both chats (docs/guide/plans.md). Empty, or missing, plans are off; a mistyped date stops all four
at start-up and says how to write it. Set it last, after the bank details were compared
on the admin page's Pembayaran section. Type it at least one day ahead, never as today: a business made earlier the same day could already have a link or a join request. (Joining and
letting people in are refused there too, bug 180, but a day's notice keeps it from mattering.)

**`AVA_UNPAID_DELETION_ON=true`** lets the daily job delete accounts unpaid for 30 days
(D160). Unset, nobody is deleted for not paying: the admin hears once for each account that
would have gone, which is a way to check the job before switching it on. The `jobs`
service reads it at each run. Yosan's API reads it when it starts, only to stop repeating the last
warning while it is off, so restart `ava` after a change:
`docker compose -f compose.prod.yaml up -d --no-deps ava`.

**Deploy the deletions job before the start day.** It keeps the day it sees in the table
`kept_start_day` and deletes nobody once the setting says another one
([guide](guide/unpaid-deletion.md)). If it first sees the day more than 33 days late (the 3
extra days and the 30 frozen ones), it can't tell the right day from a mistyped one: it
deletes nobody and tells the admin. If the day in `.env` is wrong, correct it there. Only if it
is right, set the row by hand, with the owner's login and your own start day in place of this
one:

```bash
docker compose -f compose.prod.yaml exec -T db psql -U ava_owner -d ava -c "INSERT INTO kept_start_day (is_kept, day) VALUES (true, '2027-01-15') ON CONFLICT (is_kept) DO UPDATE SET day = excluded.day, told_about = NULL"
```

**To move the start before it has come,** type today or a later day, and before the night the jobs
run (02:45, [backups.md](backups.md)). If the job sees the new day only after it has passed, it takes it for a mistake. Then
empty the setting for one night and set the day again.

The same goes for a wrong day the job believed, such as one typed a month too early and seen
after it had passed: the job then asks for the wrong day back. Set the row by hand to the right
day, with the command above.

**Once the day has passed, never change it.** To turn plans off, empty it. To turn them on
again, put the same day back. A later day would hand everyone a new free month that
swallows days already paid, so paid days that fell in the gap are given back by hand. Receipts sent while
the day was empty still count toward that month once it is back; questions asked then
don't (bug 175, left as it is: the off switch is for emergencies).
Restart all four after a change:
`docker compose -f compose.prod.yaml up -d --no-deps ava web bot whatsapp`. From then on, even
before the day itself, newcomers read the free month and the price before they agree (D160).

**The release with migrations 0095 to 0097 (D160):** 0095 marks everyone already there a
test user, who never pays. **Never take 0095 down and up again on the live database once new
people have joined:** going up again would mark them test users too. 0096 deletes rows that
still say Gratis, and stops, changing nothing, if a kept payment for Gratis holds money: sort
that payment out by hand, then run it again. 0097 adds the free-month list and fills the day each older
reminder was owed. The deletion job needs `AVA_MASTER_KEY`, as the blocked list does, or a
deleted account leaves no fingerprint and could have a second free month. Nobody is deleted for
not paying without it.

**The two releases after it:** 0099 (D161) lets the admin's page take someone off that list, and
adds a mark on the person for a free month the admin gave. Then 0098 (D160) adds the tables of
the deletion for not paying. It runs after 0099 although its number is lower, so
`alembic history` lists 0097, 0099, 0098.

**After those:** 0100 (D162) adds the table of loan payments, empty: entries saved before it never
lowered a loan, and still don't. Taking it down drops the payments, so loans read as last typed;
the entries stay.
**Don't deploy it before Telegram, WhatsApp and the web show the loan** (D162, the next release):
until then a payment lowers its loan without saying so, and one that fits two loans can't be saved.

## Languages

Yosan offers Indonesian and English. Japanese is switched off, not deleted (D154):
`AVA_JAPANESE_ON=true` in `.env` turns it on; `false`, or nothing set, is off. Only Yosan's
API reads it. Nobody's saved language changes either way: someone saved as Japanese reads English
while it is off, and Japanese again once it is on.

The bot, WhatsApp and the web ask Yosan's API for its languages once, when they start, so
restart them after it is healthy (`--wait`; without it the second line can start them while
the API is still starting, and they keep Indonesian and English):

    docker compose -f compose.prod.yaml up -d --wait --no-deps ava
    docker compose -f compose.prod.yaml up -d --no-deps bot whatsapp web

One that starts while the API is down offers Indonesian and English until its next restart.

## When something is wrong

- **The web app says Yosan can't be reached:** `docker compose -f
  compose.prod.yaml logs ava`. The web back end answers 503 while Yosan is down.
- **Telegram login is refused:** the domain set with @BotFather must be the
  page's own name, and the server's clock must be right (logins older than an
  hour are refused). Meanwhile, `/web` in the bot sends a sign-in link that
  needs no domain; set `AVA_WEB_URL` to the web app's address.
- **The pipeline doesn't run:** step 8's `schedule list` should say RUNNING for both.
  Then `docker compose -f compose.prod.yaml logs pipeline-code pipeline`: a daemon that
  can't reach the code server says so every minute.
- **WhatsApp doesn't answer:** `logs whatsapp waha`. WAHA's webhooks refused with 401 or
  403: the session's HMAC key isn't `WAHA_WEBHOOK_HMAC_KEY`. A session not WORKING: see the
  ban plan.
- **Nobody hears about newcomers:** `AVA_ADMIN_TELEGRAM_ID` in `.env`, and the
  admin must have started the bot once (Telegram lets a bot message only
  people who did).
