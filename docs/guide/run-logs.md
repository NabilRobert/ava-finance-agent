# The run logs: from "Logs" to a run from months ago (D101)

[Back to the guide](../guide.md)

## What the person sees

The admin is on Proses Yosan ("Yosan at work"), which only looks back a day or a week.
They press **Logs** in its header (a history icon on a phone) and get every request Yosan
has ever handled, newest first, grouped by day, 50 at a time. Scrolling to the foot of the
list (or pressing "Load older") brings the next, older 50; the filters at the top (kind,
problems only, person, category, request id, and a span of days) narrow the list.

## The flow

One real run. The admin wants to see what went wrong for a made-up person, Dewi, back in
September. They open Logs, pick Dewi, tick "problems only", then scroll down.

1. **The link.** `web/src/layout/AppShell.vue: HEADER_LINKS` maps the `activity` page to
   `logs`, so Proses Yosan's desktop header shows a link to it. On a phone,
   `web/src/components/admin/ActivityPhoneHeader.vue` draws the history icon, a
   `RouterLink` to `{ name: 'logs' }`. The page itself is listed in
   `web/src/lib/pages.ts: PAGES` as `logs`, path `/admin/activity/logs`, audience
   `'admin'`. It is not in `SIDEBAR` or `BOTTOM_BAR`: you only reach it from Proses Yosan.
2. **The page guard.** `web/src/App.vue` calls `web/src/lib/pages.ts: mayOpen`, which for an
   `'admin'` page returns `viewer.isAdmin`. Anyone else is sent to their landing page. This
   only hides the page; the real checks are on the servers (steps 6 and 8).
3. **The first page.** `web/src/pages/LogsPage.vue: onMounted` calls `load`, and also
   `loadApprovedPeople` (`/api/admin/people`) to fill the person picker. `load` bumps
   `listNumber` (a counter that says "this is list number 7"), then calls `pageWithRows()`
   with no cursor, meaning "the newest page".
4. **The filter.** `LogsPage.vue: filter` gathers the picked values into a `HistoryFilter`.
   `web/src/lib/activity.ts: loadHistory` turns it into query parameters. The day span is
   turned into exact moments on the admin's own device clock by `dayStartMoment`: "From
   1 Sep" becomes the moment 1 Sep starts; "To 30 Sep" becomes the moment *1 Oct* starts
   (`addDays(toDay, 1)`), so the whole of 30 Sep is included. Empty values are dropped by
   `web/src/lib/api.ts: urlFor`, so an open end simply isn't sent.
5. **The request.** The browser calls
   `GET /api/admin/activity/history?user_id=…&only_problems=true&since=…&until=…` on the
   web back end. There is no `limit` in it, and the web adds none, so Ava picks the size
   (step 9).
6. **The web back end checks the admin.** `src/web/sessions.py: signed_in` reads the
   session cookie and sets `is_admin` only when the session's Telegram id equals
   `settings.admin_telegram_id`. `src/web/routes/business.py: activity_history` then calls
   `_activity_from_ava`, whose first line is `admin_only(person)`: anyone else gets 403
   "the admin console is for the admin only".
7. **The web back end forwards to Ava.** `_activity_from_ava` validates the query with its
   own `HistoryFilter` (`src/web/routes/business.py`), dumps it (`model_dump(exclude_none=True)`,
   so a limit nobody gave is left out), and adds `viewer_user_id` = the admin's own user id
   from the session. That id lets Ava show the admin's own runs in full. It sends the call
   through `src/ava_client/__init__.py: AvaClient.call` with the `X-Admin-Key` header
   (`admin_headers`) on top of the usual caller key.
8. **Ava checks the keys.** The router in `src/ava/api/activity.py` is built with
   `dependencies=[Depends(admin_only)]`. `src/ava/api/people.py: admin_only` calls
   `src/ava/api/shared.py: require_admin`, which compares `X-Admin-Key` with
   `hmac.compare_digest` (401 if wrong, 503 if Ava has no admin key set). Every Ava route
   also needs `X-Caller-Key` (`shared.py: caller_only`).
9. **Ava checks the filter.** `src/ava/api/activity.py: HistoryFilter` (a Pydantic model)
   checks the values: `limit` 1 to 200 (`HISTORY_PAGE`, 50, when none was sent), `kind` must be a real `RequestKind`, dates must
   carry a time zone (`AwareDatetime`), and `has_whole_cursor` refuses a cursor with only
   one of its two halves (422). `history` then builds an
   `src/ava/activity/overview.py: ActivityQuery`. Unlike the dashboard, `since` may be
   `None`: "from the very first request".
10. **The query.** `overview.py: page_of` calls `_found`, which calls `_request_rows`. That
    collects conditions: `_span` adds `started_at >= since` and `started_at < until` (and,
    on older pages, the cursor, step 14); then the person (`user_id = …`) and
    `_problem()` (status failed or refused, or any grade that didn't pass). The SQL reads,
    roughly:

    ```sql
    SELECT … FROM requests
    WHERE started_at >= :since AND started_at < :until
      AND user_id = :dewi AND (status IN ('failed','refused') OR EXISTS (failed grade))
    ORDER BY started_at DESC, request_id DESC
    LIMIT 50
    ```

    The index `requests_started_at` from migration 0062 lets Postgres walk the rows in
    that order and stop after 50, instead of reading and sorting the whole table.
11. **Who shows by name.** `overview.py: _shown` asks `src/ava/activity/details.py:
    shown_people` and `shown_details` which of these rows may show in full (the admin's
    own, and people on agreement v3). Everyone else's rows stay metadata only: kind,
    status, timings, cost, a 6-letter tag (`_tag`, `TAG_LENGTH = 6`).
12. **The cursor for the next page.** `overview.py: next_cursor` looks at what was read.
    If the read came back full (50 rows for a limit of 50), there may be more, so the
    cursor is the last row's `(started_at, request_id)`. If it came back short, it reached
    the oldest match, and the cursor is `None`.
13. **Back to the page.** `page_of` adds each request's steps and grades (`_children`) and
    returns an `ActivityHistoryResponse`: `requests` plus `next_cursor`. The web back end
    adds `traces_url` (where trace links point) and passes it on. `LogsPage.vue: load`
    checks the answer is still for the current `listNumber`, stores the rows and the
    cursor, and `web/src/components/admin/RequestStories.vue` draws them with a heading
    per day (`web/src/lib/dates.ts: withDayHeadings`). Days outside this year carry their
    year.
14. **The next page.** Below the list sits a "foot". `web/src/lib/whenSeen.ts: whenSeen`
    watches it with an `IntersectionObserver` and fires when it comes within 400 px
    (`NEAR_PX`) of view; the "Load older" button does the same. Either calls
    `LogsPage.vue: loadOlder`, which sends the same filter plus
    `before_at` / `before_id` = the stored cursor. On Ava, `_span` adds
    `(started_at, request_id) < (before_at, before_id)`, so the next 50 start just after
    the last row the admin saw. The new rows are appended, the cursor moves, and when a
    page comes back with `next_cursor: null` the foot says the list has reached its end.

## Diagram

```mermaid
sequenceDiagram
    participant Page as LogsPage.vue
    participant Web as web: business.py
    participant Ava as Ava: api/activity.py
    participant Q as activity/overview.py
    participant DB as requests (index 0062)
    Page->>Web: GET /api/admin/activity/history?user_id&only_problems&since&until
    Web->>Web: signed_in + admin_only (session's Telegram id)
    Web->>Ava: GET /v1/admin/activity/history + viewer_user_id, X-Admin-Key
    Ava->>Ava: admin_only (X-Admin-Key), HistoryFilter checks
    Ava->>Q: page_of(ActivityQuery)
    Q->>DB: WHERE filters ORDER BY started_at DESC, request_id DESC LIMIT 50
    DB-->>Q: 50 rows
    Q->>Q: _shown, next_cursor = last row
    Q-->>Ava: requests + next_cursor
    Ava-->>Web: ActivityHistoryResponse
    Web-->>Page: + traces_url
    Note over Page: foot comes into view (whenSeen)
    Page->>Web: same filter + before_at, before_id
    Web->>Ava: forwarded
    Ava->>DB: ... AND (started_at, request_id) < (before_at, before_id)
    DB-->>Page: next 50, or a short page and next_cursor null
```

## Side paths

- **A category.** A category lives in the content, not the metadata, so it can't be a
  `WHERE`. `overview.py: _by_category` reads the next 200 requests (`CATEGORY_SCAN`,
  `src/ava/activity/category.py`) among people who may show in full (`everyone_shown`),
  opens their details, and keeps the matches. `next_cursor` then points after the 50th
  match, or after the 200th row read. A rare category can give a page with no rows but a
  cursor, so `LogsPage.vue: pageWithRows` reads on at once, up to `MAX_EMPTY_PAGES` (10),
  and then the foot shows "Shown back to <day>" with the button.
- **A request id.** With `request_id` set, `_found` looks that one request up at any age
  and ignores the rest of the filter; `next_cursor` is `None`. A looked-up draft also
  brings its save request along (`_linked_saves`).
- **A full last page.** If exactly 50 rows were left, the read is "full" and a cursor is
  returned; the next call gets zero rows and `next_cursor: null`. One extra small request,
  then the end message.
- **The filter changes mid-scroll.** `load` bumps `listNumber`; a late older page with the
  old number is dropped, so two filters never mix in one list.
- **Errors.** If the newest page fails, the list gives way to an `ErrorState` with Retry
  (`problem`). If an older page fails, the list stays and the foot shows why
  (`olderProblem`). A half cursor gets 422 from Ava, forwarded as is. If the web back end
  has no admin key set, `settings.require` raises "AVA_ADMIN_KEY is not set: add it to
  .env …".
- **No IntersectionObserver** (old browsers, tests): nothing is watched, and the button
  does the job.

## Safety rules

| Rule | Where (file: function) |
| --- | --- |
| The page is offered to the admin only | `web/src/lib/pages.ts: mayOpen` (via `App.vue`) |
| The web route answers the admin only (403 otherwise) | `src/web/sessions.py: signed_in`, `admin_only`; `src/web/routes/business.py: _activity_from_ava` |
| Ava's route needs the admin key (401 / 503) | `src/ava/api/people.py: admin_only` -> `src/ava/api/shared.py: require_admin` |
| Every Ava route needs the caller key | `src/ava/api/shared.py: caller_only` |
| The viewer id comes from the session, never the browser | `src/web/routes/business.py: _activity_from_ava` (the web `RunFilter` has no `viewer_user_id` field) |
| Other people's runs are metadata only; only the admin and people on agreement v3 show in full | `src/ava/activity/overview.py: _shown`, `src/ava/activity/details.py: shown_details` |
| A cursor is both halves or neither | `src/ava/api/activity.py: HistoryFilter.has_whole_cursor` |
| At most 200 rows a call | `src/ava/api/activity.py: MAX_REQUESTS`, and the web's `HistoryFilter.limit` |

## Where to change things

- **To change how many rows a page holds,** edit `HISTORY_PAGE` in
  `src/ava/api/activity.py`. The web sends no limit of its own, so that one constant sizes
  the page (`src/web/routes/business.py: HistoryFilter`). Proses Yosan's window is
  `WINDOW_REQUESTS` in `src/ava/api/activity.py`.
- **To change how far a category page reads,** edit `CATEGORY_SCAN` in
  `src/ava/activity/category.py`.
- **To change how many empty category pages are read before stopping,** edit
  `MAX_EMPTY_PAGES` in `web/src/pages/LogsPage.vue`.
- **To add a filter,** add it to `RunFilter` in three places:
  `src/ava/api/activity.py`, `src/web/routes/business.py`, `web/src/lib/activity.ts`
  (`runParams`), then use it in `src/ava/activity/overview.py: _request_rows`.
- **To change how early scrolling loads the next page,** edit `NEAR_PX` in
  `web/src/lib/whenSeen.ts`.
- **To change the words,** edit `activity.logs` in `web/src/i18n/*/activity.ts`.
- **To change the day headings,** see `web/src/lib/dates.ts: withDayHeadings` and
  `RequestStories.vue: headingOf`.

## Glossary

- **Keyset paging (cursor):** a way to ask for "the next page" by saying where the last
  page ended, not by counting rows. Like a bookmark: "the last run I saw started at
  10:02:07 and has id 3f2a…; give me the 50 before it". Here the bookmark is
  `RunCursor(started_at, request_id)` in `src/ava/api/activity_models.py`, built by
  `src/ava/activity/overview.py: next_cursor`, and used in `_span`.
- **Why not OFFSET:** OFFSET says "skip the first 100 rows, give me the next 50". The
  database still reads and throws away those 100, so page 200 is slow. Worse, if three new
  runs arrive while you scroll, every row moves down by three and you see three runs twice.
  A keyset starts after a fixed row, so new runs can't shift it, and the index jumps
  straight to the spot.
- **Why the id is in the cursor:** two requests can start in the same microsecond. With
  only `started_at`, one of them could be skipped or repeated at a page edge. Adding
  `request_id` (unique) gives every row one exact place in the order.
- **Row comparison `(a, b) < (x, y)`:** Postgres compares the pairs left to right: true if
  `a < x`, or `a = x and b < y`. That is exactly "older than the bookmark".
  `sqlalchemy.tuple_` builds it in `_span`.
- **Index `requests_started_at` (migration 0062):** a sorted lookup on
  `requests (started_at, request_id)`, in `migrations/versions/0062_requests_started_at.py`
  and declared in `src/ava/metadata/tables.py`. Before it there was no index on
  `started_at`, so every page, and Proses Yosan's window too, read the whole table, which
  only grows (request metadata stays until its person is deleted). The index is stored
  ascending; Postgres reads it backwards for newest first. It was made with a plain
  `CREATE INDEX` (a brief write lock) because `CONCURRENTLY` can't run inside a migration's
  transaction.
- **`next_cursor`:** the bookmark Ava returns with each page; `null` means nothing older
  matches. `src/ava/api/activity_models.py: ActivityHistoryResponse`.
- **`listNumber`:** a counter in `LogsPage.vue`; each new filter gets a new number, and
  answers for an old number are thrown away.
- **`whenSeen`:** a small helper that runs a function when an element scrolls near the
  view. `web/src/lib/whenSeen.ts`.
