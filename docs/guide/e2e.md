# The browser journeys (Playwright)

[Back to the guide](../guide.md)

## What they are

The vitests in `web/tests/` check each sign-in screen on its own, with the server faked.
The journeys in `web/e2e/specs/` check the whole way through, in a real browser, against
the real Ava, the real web back end and the built page: from the first screen to Home, by
email code, password and Telegram, and the unhappy turns (no account yet, Cancel sign-up,
a /web link while signed in). CI runs them in Chromium and WebKit; on a laptop they run
on demand, Chromium only:

```bash
make test-db         # the test Postgres on localhost:55450
cd web && npm run e2e   # builds the page, then runs every journey
E2E_ALL_BROWSERS=1 npm run e2e   # WebKit too (after `npx playwright install webkit`)
```

Only `npm run e2e` rebuilds `web/dist`. A bare `npx playwright test -c e2e/playwright.config.ts`
runs against the last build, so a stale build fails like a real bug: run `npm run build` first.

## The flow

Synthetic example: the journey "an email code signs an account in".

```mermaid
sequenceDiagram
  participant Spec as signIn.spec.ts
  participant Stack as stack.py (one process)
  participant Page as Chromium
  Spec->>Stack: worker starts: spawn, wait for "E2E READY"
  Stack-->>Spec: web and outbox addresses
  Spec->>Stack: POST /people/email (outbox)
  Spec->>Page: goto /, Sign in, type the email, Continue
  Page->>Stack: POST /api/login/email/code (web back end, then Ava)
  Stack->>Stack: FakeEmailSender keeps the code
  Spec->>Stack: GET /code?to=... (outbox)
  Spec->>Page: type the code
  Page->>Stack: POST /api/login/email
  Page-->>Spec: Home shows
```

1. **The worker's stack.** `web/e2e/support/fixtures.ts: test` has a worker fixture,
   `stack`, which calls `web/e2e/support/stack.ts: startStack`. That runs
   `uv run python web/e2e/stack.py` and waits for its `E2E READY {...}` line.
2. **The stack.** `web/e2e/stack.py: main` makes a fresh database `e2e_<random>`
   (`create_database`: `ops/db/roles.sql`, `ops/db/extensions.sql`, then Alembic to head,
   as `tests/conftest.py` makes the pytest one). It builds Ava with the pytest harness's
   `tests/support/web_harness.py: ava_http`, passing `FakeEmailSender` in, and the web back
   end with `web_app_on`: the switches on (email sign-in, web sign-up, reports), the built
   page from `web/dist`, the Turnstile check faked. The fake sender is passed in only here;
   no production entry point can reach it. `serve` puts each app on a free port on
   127.0.0.1, and SIGTERM stops both and drops the database.
3. **The outbox.** `web/e2e/outbox.py: outbox_app` is a second small app beside the web,
   so the app itself gains no route. It gives the spec what a person would have: the code
   in their inbox (`/code`), a signed Telegram login (`/telegram-login`), the bot's side of
   Connect (`/bot/connect`: claim, then Connect or Not me) and of /web (`/bot/web-link`).
   It also makes approved people (`let_in`, `add_email`).
4. **The page.** `fixtures.ts` opens each page in English (`ava-lang`) and
   `web/e2e/support/thirdParty.ts: standInForThirdParties` serves stand-ins at Telegram's and
   Cloudflare's script addresses: the login widget answers with the login armed by
   `yosan.armTelegramLogin`, and Turnstile passes at once. The run calls no one outside.
5. **The spec.** It uses test ids (`data-test`) and the English words from the i18n files
   (`web/e2e/support/words.ts: say`), never typed English.

## Where to change things

- **Add a journey:** a new `web/e2e/specs/<topic>.spec.ts`, importing `test` and `expect`
  from `../support/fixtures`. Make the people it needs with `yosan.newPerson()`, so it never
  shares an account with another journey on the same worker.
- **Give the bot or the inbox a new move:** a route in `web/e2e/outbox.py` and a method
  on `Yosan` in `web/e2e/support/fixtures.ts`.
- **Change a switch the journeys run with:** `web/e2e/stack.py: web_app_on` and `main`.
- **Browsers, workers, retries:** `web/e2e/playwright.config.ts`.
- **Two runs at once on one machine** (two terminals, or agents): each needs its own
  `--output <folder>`, because Playwright empties its output folder when a run starts.
