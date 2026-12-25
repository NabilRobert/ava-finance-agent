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

## The phone fit journey

`web/e2e/specs/phoneFit.spec.ts` checks that every screen fits a phone. A page wider than
the screen makes a phone browser zoom the whole page out, and the fixed bottom bar moves
with the zoom: that was the report it guards (Account on a Samsung phone, larger text).

1. **The phone.** `web/e2e/support/phone.ts: phoneContext` opens a 360×640 (or 390×844)
   screen with touch and, in Chromium, the phone's zoom-to-fit. With a text scale it runs
   `enlargeText`, which grows every px font size in the page's stylesheets and the root size
   that rem follows, as a browser's text size setting does (130%: Samsung Internet's larger
   text). `fillForWidths` gives the person data at the app's limits: 40-character kind and
   category names, one without a space, and Rp 987.654.321.
2. **The walk.** Each page is opened as a person opens it, from the bar or from More, with
   every answer from Yosan slowed by 400ms so the loading state shows. The admin walks the
   admin pages, then a business's pages with a long business name in the header's switch
   (`showLongBusiness`).
3. **The measure.** `web/e2e/support/fit.ts` records a frame on every animation frame while
   the page opens (`startFrames`, `stopFrames`), and one once it has settled
   (`settle`: no request for 300ms, finite animations done). Each frame must be no wider than
   the screen, not zoomed out, with the bar across the screen at its foot (`problemsIn`).
   Once settled, nothing may run past the screen's edge where no scroll box reaches it: a
   page opened from More and the sign-in layout clip, so the page itself would not widen.
   The page's last link or button must scroll clear of the bar and take a trial tap.
   A failure names the element that sticks out, and attaches a screenshot.

It runs 360 wide at 100% and 130% text and 390 wide at 115%; `PHONE_FIT_ALL=1` runs every
size at every text size. Run just it with
`npx playwright test -c e2e/playwright.config.ts e2e/specs/phoneFit.spec.ts`.

## Where to change things

- **Add a journey:** a new `web/e2e/specs/<topic>.spec.ts`, importing `test` and `expect`
  from `../support/fixtures`. Make the people it needs with `yosan.newPerson()`, so it never
  shares an account with another journey on the same worker.
- **Give the bot or the inbox a new move:** a route in `web/e2e/outbox.py` and a method
  on `Yosan` in `web/e2e/support/fixtures.ts`.
- **Change a switch the journeys run with:** `web/e2e/stack.py: web_app_on` and `main`.
- **Check a new page on a phone:** add its path to `PERSON_PAGES` or `ADMIN_PAGES` in
  `web/e2e/specs/phoneFit.spec.ts`.
- **Browsers, workers, retries:** `web/e2e/playwright.config.ts`.
- **Two runs at once on one machine** (two terminals, or agents): each needs its own
  `--output <folder>`, because Playwright empties its output folder when a run starts.
