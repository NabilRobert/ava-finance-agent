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
   end with `web_app_on`: the switches on (email sign-in, web sign-up, reports, and plans
   with part P's made-up account, `tests/support/payments.py: PLANS_ON`; web sign-up off with
   `E2E_WEB_SIGNUP=off`, which a spec asks for with `test.use({ isWebSignUpOn: false })` in
   `support/fixtures.ts`, and gets a worker and a stack of its own), the built page from
   `web/dist`, the Turnstile check faked. The fake sender is passed in only here;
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

## The Paket journey

`web/e2e/specs/paket.spec.ts` walks a payment through both pages (D135, D136). A person
signs up for Pribadi on Paket, sees the made-up account and sends a 1×1 PNG proof, then
signs out. The admin signs in on the same page, approves the request in Pembayaran after
"Has the money arrived?", and signs out. The person signs back in, sees the code, and
Aktifkan makes Pribadi active. A second journey, at phone size, checks that both pages lead
back to More.

## The phone fit journey

`web/e2e/specs/phoneFit.spec.ts` checks that every screen fits a phone. A page wider than
the screen makes a phone browser zoom the whole page out, and the fixed bottom bar moves
with the zoom: that was the report it guards (Account on a Samsung phone, larger text).
`web/e2e/specs/phoneFitSheets.spec.ts` opens the sheets, drawers and confirm boxes once, at
360 wide with 130% text, where they spill first. Logs' filter menu is opened at every size
in the admin walk, since its chip sits near the screen's edge only at some.
`web/e2e/specs/phoneFitBreathing.spec.ts` holds every endless animation at its peak (a
breathing button at 103.5%) and measures the first pages a new person sees: the walk reads
one frame at whatever point the breath is, so a button too big only at the peak failed by
chance (bug 146).

1. **The phone.** `web/e2e/support/phone.ts: phoneContext` opens a 360×640 (or 390×844)
   screen with touch and the phone's zoom-to-fit (`isMobile`, in Chromium and WebKit; Playwright
   has none in Firefox). With a text scale, `web/e2e/support/textSize.ts` grows the text as a
   browser's text size setting does (130%: Samsung Internet's larger text): every px font size
   in the stylesheets, the custom properties a font size reads (`var(--label-size, 13px)`), px
   font sizes the page sets on an element's own style, and the root size that rem follows.
   `fillForWidths` gives the person data at the app's limits: 40-character kind and category
   names, one without a space, and Rp 987.654.321.
2. **The walk.** `web/e2e/support/phoneWalk.ts` opens each page as a person opens it, from the
   bar or from More, with every answer from Yosan slowed by 400ms so the loading state shows.
   Home is opened twice by its address: with no entries, when it is another page
   (`HomeEmpty.vue`), and once the data is in. The walks: the sign-in screens
   and the public pages (`/terms`, `/about`, `/report`, signed out); the sign-up screens from
   the code to the first setup (the agreement, Connect Telegram, its wait, the username);
   every person page; the admin pages; and a business's pages with its long name in the header (`showLongBusiness`),
   then More, Sheet and Assets.
3. **The measure.** `web/e2e/support/fit.ts` records a frame on every animation frame while a
   screen opens (`startFrames`, `stopFrames`; a page opened by its address records from its own
   first frame), and one once it has settled (`settle`: no request for 300ms, finite animations
   done; it fails, naming what it waited on, after 10s of requests or 5s of animations). The
   measuring runs in the page, installed as init scripts: `fitPage.ts` (boxes of elements and
   of runs of text), `fitClip.ts` (what clips what) and `fitFrame.ts` (the frame, the bar, the
   foot). In every frame:
   - the page is no wider than the screen, and not zoomed out;
   - no element and no text runs past the box that clips it (the screen's left edge, a page
     opened from More, the sign-in layout, a card that hides its overflow), unless a box that
     scrolls sideways (`overflow-x: auto`; a list that only scrolls up and down doesn't count)
     or an ellipsis (`truncate`) holds it. While an animation moves content (a slide-in), only
     its width is judged: it must not be wider than the box it lands in;
   - no element and no text spills out of the nearest box with a visible edge (a card, a
     confirm box, a button: a border or a background), even on screen. Menus and badges placed
     over the page (absolute or fixed) may. While an animation moves the content, or its box,
     or a block around both (a page sliding in from More), this waits for the settled frame:
     moving together can't open a gap, but WebKit has measured one mid-slide;
   - the bar (`[data-test=bottom-bar]`) is `position: fixed`, spans the screen, and sits at its
     foot. A signed-in page must show it.

   Once settled, no line of text may lie on another text by a third of its height or more
   (`fitOverlap.ts`): the widths can't show a row too low for larger text (bugs 262, 263).
   Only what is seen counts, and the page under a sheet or menu isn't judged.

   Then, scrolled to the end, main's last block and the lowest link or button must end clear of
   the bar (and of the raised Ask button, which rises about 18px above it in the middle), and a
   trial tap must land on that link. A failure names the element or text that sticks out, and
   attaches a screenshot.

It runs 360 wide at 100% and 130% text and 390 wide at 115%; `PHONE_FIT_ALL=1` runs every
size at every text size. Run just it with
`npx playwright test -c e2e/playwright.config.ts e2e/specs/phoneFit`.

**What it doesn't see:** text spilling out of a box up or down (a label that wraps inside a
fixed-height button), and the walk is in English only.

## The sign-in fit journey

`web/e2e/specs/signInFit.spec.ts` checks the sign-in page's first screen as live: web sign-up
off and a WhatsApp number, so it is Sign in with the email form, "Chat on WhatsApp" and
Telegram. It measures the page's scroll (`scrollHeight` against the window's height) at the
ten sizes `web/tests/signInFits.test.ts` lists, from 375x667 to 1440x900, in id, en and ja and
every theme, and that the email form, WhatsApp and Telegram come in that order. With
Telegram's error showing, on the three phone sizes, the way in and the error must be in view.
The other journeys have sign-up on, so they open on the choice: this screen scrolled by up to
153px on phones before any check saw it (bug 162).

## The fonts journey

`web/e2e/specs/signInFonts.spec.ts` holds the font files back, as a slow connection does, and
checks three things on the first sign-in screen, at four phone sizes, in English and Indonesian:

- let through one by one, no button moves once it can be tapped (bugs 294 and 301), in every
  theme, and in FF4 with larger text too;
- when the fonts never come, the buttons show after 3 seconds, and work;
- fonts that come later than that move the buttons by one line at most. Not in DUN, whose
  headline can't be matched (`web/src/stand-in-fonts.css` says why).

## Where to change things

- **Add a journey:** a new `web/e2e/specs/<topic>.spec.ts`, importing `test` and `expect`
  from `../support/fixtures`. Make the people it needs with `yosan.newPerson()`, so it never
  shares an account with another journey on the same worker.
- **Give the bot or the inbox a new move:** a route in `web/e2e/outbox.py` and a method
  on `Yosan` in `web/e2e/support/fixtures.ts`.
- **Change a switch the journeys run with:** `web/e2e/stack.py: web_app_on` and `main`.
- **Check the sign-in page at a new size:** add it to `SIZES` in
  `web/e2e/specs/signInFit.spec.ts` and to the list in `web/tests/signInFits.test.ts`.
- **Check a new page on a phone:** add its path to `PERSON_PAGES` or `ADMIN_PAGES` in
  `web/e2e/specs/phoneFit.spec.ts`; a public page to `PUBLIC_PAGES`. A new sheet or menu: a
  line in `web/e2e/specs/phoneFitSheets.spec.ts` that opens it.
- **Change what counts as fitting:** the in-page measures in `web/e2e/support/fitClip.ts`
  (cut off, spilled) and `fitFrame.ts` (the bar and the foot); their limits in
  `fit.ts: SETTINGS`. Text on text: `fitOverlap.ts`, with its own.
- **Browsers, workers, retries:** `web/e2e/playwright.config.ts`.
- **Two runs at once on one machine** (two terminals, or agents): each needs its own
  `--output <folder>`, because Playwright empties its output folder when a run starts.
