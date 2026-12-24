# The run logs: from "Logs" to a run from months ago (D101)

[Back to the guide](../guide.md)

Yosan at work shows the last day or week. The Logs page shows every request Yosan has
handled, newest first, a page at a time. This follows one page load and one "load older".

```mermaid
sequenceDiagram
    participant Page as LogsPage.vue
    participant Web as web: business.py
    participant Ava as Ava: api/activity.py
    participant DB as requests table
    Page->>Web: GET /api/admin/activity/history?since=…
    Web->>Ava: GET /v1/admin/activity/history (+ the admin's id)
    Ava->>DB: started before the cursor, newest first, 50 (index 0062)
    DB-->>Ava: rows
    Ava-->>Web: requests + next_cursor
    Web-->>Page: + traces_url
    Page->>Web: the foot is seen: before_at, before_id = next_cursor
```

1. **The button.** On Yosan at work the header links to Logs: the desktop's header link
   (`web/src/layout/AppShell.vue: HEADER_LINKS`) and the phone header's history icon
   (`web/src/components/admin/ActivityPhoneHeader.vue`). The page is `logs` in
   `web/src/lib/pages.ts`, for the admin only.
2. **The first page.** `web/src/pages/LogsPage.vue: load` calls
   `web/src/lib/activity.ts: loadHistory`. That turns the span of days into moments on this
   device's clock (`dayStartMoment`), up to the start of the day after To, and adds the
   filters.
3. **The web.** `src/web/routes/business.py: activity_history` checks the admin, adds their
   id (so their own runs show in full) and forwards to Ava, as the window does
   (`_activity_from_ava`).
4. **Ava.** `src/ava/api/activity.py: history` checks the filter (`HistoryFilter`: both
   halves of a cursor or neither) and builds an `ActivityQuery` with no lower bound unless
   one is given. `src/ava/activity/overview.py: page_of` reads the rows
   (`_request_rows`), with `_span` adding the days and the cursor:
   `(started_at, request_id) < (cursor)`, newest first. The index `requests_started_at`
   (migration 0062) finds the place.
5. **Where the next page starts.** `src/ava/activity/overview.py: next_cursor` gives the
   last row's start and id when the read was full, or nothing when it reached the oldest
   request. A category reads 200 rows and lists the matches, so its cursor moves past what
   was read. A page with no match but a cursor isn't the end: `LogsPage.vue: pageWithRows`
   reads on at once, up to `MAX_EMPTY_PAGES` (10), and then the foot offers older pages
   rather than saying nothing matched.
6. **The list.** `web/src/components/admin/RequestStories.vue` shows the stories with a
   heading for each day (`web/src/lib/dates.ts: withDayHeadings`), the same component
   Yosan at work uses without the headings.
7. **Older pages.** `web/src/lib/whenSeen.ts: whenSeen` notices the foot coming into view
   and calls `LogsPage.vue: loadOlder` with the cursor; the "Load older" button does the
   same. A page that comes back after the filter changed is dropped (`listNumber`).

**What stays private:** the same as Yosan at work. Other people's runs are metadata only;
the admin's own and those of people on agreement v3 show in full
(`src/ava/activity/details.py: shown_details`).
