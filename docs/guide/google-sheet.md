# The flow of the Google Sheet: from a shared sheet to both tabs written (A6a, D62)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

A person's holdings, kept current in a sheet in their own Google Drive. Yosan never makes
the sheet: the person shares an empty one with Yosan's service account, and a queue keeps
it up to date. Part 2 is the engine and its API; part 3 adds `/sheet` on Telegram, the
web's pass-through (`src/web/routes/sheet.py`), the buttons on a connected sheet and the
message when one is lost. The web card is `web/src/components/sheet/SheetCard.vue`, on
`SheetPage.vue`. The design is
`docs/planning/assets-google-sheet-design.md`.

```mermaid
flowchart LR
    code["POST .../sheet/code<br/>link.py: new_code"] --> a1["the person types the code in A1"]
    a1 --> check["POST .../sheet/check<br/>connect.py: check_sheet"]
    check --> copy["templates.py: copy_both"]
    copy --> row[(sheet_connections<br/>id sealed)]
    row --> due[(sheet_updates)]
    save["a holding, amount or kind saved"] -->|trigger mark_sheet_due| due
    prices["ava fetch-prices"] -->|queue.py: queue_refresh| due
    due --> loop["queue.py: run_sheet_queue<br/>50 calls a minute"]
    loop --> update["update.py: update_sheet"]
    update --> render["render: render_update"]
    render --> google["google.py: batch_update"]
```

1. **Switching it on.** `GET /v1/sheet/notice` and `POST /v1/people/{id}/sheet/choice`
   (`src/ava/api/sheet.py`) record the sheet's own opt-in in `feature_choices`, after
   assets (D49, D51). Switching off deletes the connection, its queue row and its code.
2. **The code.** `POST .../sheet/code` (`src/ava/sheet/link.py: new_code`) makes a
   6-character code with no look-alikes, lasting 30 minutes, and keeps only its keyed
   hash in `sheet_link_codes`.
3. **The checks.** `POST .../sheet/check` runs `src/ava/sheet/connect.py: check_sheet`:
   the link (`link.py: sheet_id_from`, never fetched), at most 10 tries an hour, the two
   reads (the tabs, then the first tab's values), A1 before emptiness, then the first
   write. Each failure is a `ConnectProblem`. A person's checks take turns (an advisory
   lock, `own_lists.py: take_turn`), so a double tap builds the tabs once.
4. **Building.** `templates.py: copy_both` copies the theme's two tabs from its template
   (the logo comes with them; a template holds no values). One request then deletes the
   empty tab and fills both tabs (`drawing.py: read_view`, then `render_update`), so the
   person never sees a tab as it was copied. The connection is saved with the sheet's id
   sealed (`sealing.py`), and `due.py: make_due` makes it due at once.
5. **Becoming due.** Migration 0038's trigger `mark_sheet_due` makes a sheet due 30
   seconds after a change, never more than 2 minutes after the first. A price fetch
   queues every sheet 40 a minute (`queue.py: queue_refresh`).
6. **The loop.** `queue.py: queue_running` starts `run_sheet_queue` with Yosan's API when
   a key is set. It holds an advisory lock, takes due rows, and paces every Google call
   (`PacedSheets`): 50 a minute, and a 429 holds everything for a minute.
7. **One update.** `update.py: update_sheet` reads the person's holdings and worth (D54)
   in their scope (`drawing.py: read_view`), copies back a tab they deleted and records
   its id before writing (so a failed write leaves no stray copy,
   `restored_tabs.py: restore_tabs`), renders the tabs in parts
   (`render/__init__.py: render_parts`), sends only a part that doesn't hash the same as
   its last write (`changed_tabs.py: requests_to_send`), and sends one `batchUpdate`.
   What counts as liquid is `holdings/worth.py: is_liquid`, the Assets page's own rule
   (D95, D103). Aset & Hutang's hidden column Q holds each owned row's group word
   ("LIKUID" or "NON-LIKUID", `render/holdings.py: _liquid_groups`), and Ringkasan's kind
   rows match it against hidden words in its column I (`render/summary_blocks.py:
   _kind_row`), so a kind whose holdings answer differently has a row under each heading.
   P stays free for A6b's row key. Each write clears both tabs whole, so a sheet drawn
   before Q gets it on its next update, with no migration.
   Google refuses a whole batch for a missing tab, a title two tabs share, or a write past
   a tab's last row, so each write sets every tab's grid size, and a name one of the
   person's own tabs has becomes "… (Yosan)" (`render/view.py: SheetView.tab_title`);
   `tests/support/sheet_fakes.py` refuses the same. Not found or read-only marks the sheet `lost`;
   Yosan's own mistake (400) pauses it; Google being busy or down retries it, and so does
   Google refusing Yosan's own key or token (`google.py: _credentials_refused` logs it),
   so the sheets carry on once the key or the clock is fixed.
8. **On Telegram.** `/sheet` (`src/bot/sheet.py: on_sheet`) answers for where the person
   is: the notice and its switch, the connect walkthrough, or the connected sheet's
   buttons (`src/bot/sheet_manage.py`). The connected sheet's message
   (`src/bot/sheet_cards.py: connected_message`) also says the sheet is read-only (Yosan
   never reads it back, so an edit there is written over) and links the web's `/sheet`
   page; the web says the same under Buka sheet (`SheetConnected.vue`) and in the Aset
   page's sheet row (`SheetLink.vue`). Its 📒 button is the Catatan tabs' switch
   (`src/bot/sheet_entries.py`): on shows the tabs' own notice and agrees to that version,
   off is at once, both through `POST .../sheet/entries` like the web's switch. The walkthrough (`src/bot/sheet_walk.py`) is an
   intro, then one message per step with ✅ Sudah; step 2 shows Yosan's address and step
   3 makes the code (`src/bot/sheet_steps.py: show_step`), so its 30 minutes start when
   it's needed. A pasted link goes to `check_link`; a refusal resends the step that fixes
   it (`REFUSAL_STEP`) with what went wrong on top, and keeps the link, so 🔁 checks it
   again. The wait is kept in the state data, not a state of its own, so "kopi 35rb" sent
   meanwhile is still an entry. The bot talks to Yosan through `src/ava_client/sheet.py`.
   The web walks the same script (`web/src/lib/sheetWalk.ts`,
   `web/src/components/sheet/SheetWalkthrough.vue`, pictures in `SheetWalkPicture.vue`)
   in `SheetCard.vue`, through `/api/sheet`. The card has its own page,
   `web/src/pages/SheetPage.vue` at `/sheet`, listed in the sidebar and under More
   even while assets are off; the page then says assets come first and links to the
   Aset page. The Aset page has a row leading there (`components/sheet/SheetLink.vue`).
9. **Managing it.** `src/ava/api/sheet_manage.py`: Perbarui sekarang (`.../sheet/refresh`,
   once a minute, `make_due`), Bahasa sheet (`PATCH .../sheet`), and Coba lagi on a lost
   or paused sheet (`.../sheet/retry`, `src/ava/sheet/retry.py: try_again`, one write now:
   a paused sheet comes back once Yosan's own request is fixed, or stays paused).
   Disconnecting, or connecting a new sheet in its place, writes one line on the old
   sheet (`src/ava/sheet/stopped.py: write_stopped_line`) and changes nothing else.
10. **A lost sheet, told once.** `src/bot/sheet_notices.py: run_lost_sheet_notices` runs
    beside polling: every minute it asks `GET /v1/sheet/lost`
    (`src/ava/sheet/notices.py: lost_to_tell`, through migration 0040's
    `lost_sheets_to_tell`) and sends each person one message with 🔁, then marks it told
    (`lost_told_at`). A new loss later is told again. Someone with only WhatsApp is told
    with their next reply (step 14).
11. **The Catatan tabs (sheet 2.1).** A connected sheet can also show the person's own
    entries from this year and last (Catatan) and their totals by month (Per bulan),
    switched on under their own notice: `GET /v1/sheet/entries-notice` and
    `POST /v1/people/{id}/sheet/entries` (`src/ava/api/sheet_entries.py`), a
    `google_sheet_entries` row in `feature_choices` (D49), off by default. The web's switch
    is `web/src/components/sheet/SheetEntriesSwitch.vue` on the sheet card. While on,
    migration 0041's triggers make the sheet due on any entry change
    (`sheet_entries_changed`) and on a receipt attached or deleted
    (`sheet_receipt_changed`, since Catatan marks receipts), both through
    `mark_entries_sheet_due`; `drawing.py: read_view` adds the entries (`entries_read.py: read_entries`,
    business entries never), and the update copies the two tabs from the theme's
    template (index 2 and 3) with a warning-only protection, once. Catatan is drawn by
    `render/entries.py`, Per bulan by `render/monthly.py`: SUMIFS formulas over Catatan,
    so they always agree with its rows. Each pair of tabs has its own hash
    (`written_hash`, `entries_written_hash`), so a price refresh doesn't rewrite Catatan.
    Switching off writes the stopped line on those two tabs only and keeps their ids, so
    switching on again rewrites the same tabs. Each entry's Sumber is its `source` (D63).
12. **After a restore.** Switching assets, the sheet or Catatan off is listed as
    `choice:<feature>:<id>:<when>` (`src/ava/deletion/restore_list.py: export_deleted`, from
    `src/ava/sheet/restore.py: choice_offs`); older lists' `sheet:<id>:<when>` lines are
    read as the sheet's. `ava deletions-reapply` switches off again anyone whose restored
    newest choice for that feature is an "on" from before then (`switch_off_again`), as
    the live switch does: the sheet's connection, queue row and codes go with the sheet
    and Catatan choices; Catatan alone forgets its tabs' last write; assets take the sheet
    with them.
13. **Off with assets, and in the export.** Switching assets off, or asking for the
    holdings' deletion (D57), switches the sheet off too, the same way as Putuskan
    (`src/ava/sheet/switch_off.py: switch_sheet_off_with_assets`). A person's export
    gains `google-sheet.csv` while a sheet is connected: its status, link and since when
    (`src/ava/sheet/export.py`).
14. **On WhatsApp (D120).** Three typed words, only while `BOT_ASSETS_OPEN` is on
    (`src/whatsapp/sheet.py: answer_sheet_word`). Connecting is the web's.
    - *"sheet"* shows the connected sheet as Telegram does. With none connected it sends a
      sign-in link to `/sheet#signin=…` (`src/whatsapp/web_link.py: sheet_page_link`). The
      page is one of `src/bot/replies.py: WebPage`, and the web keeps it in the address
      while the person types the code.
    - *"perbarui sheet"* updates it now, or tries a lost or paused one again. *"sheet mati"*
      asks, and "ya" within 10 minutes disconnects it. Both chats get their replies from
      `src/bot/sheet_answers.py`.
    - *A lost sheet* comes with the person's next reply, read by
      `src/ava/sheet/notices.py: owed_lost_sheet` and marked told once sent, in the same
      `lost_told_at` (`src/whatsapp/due_notices.py`).
    - The lines that name a button on Telegram name a word here
      (`src/whatsapp/sheet_lines.py`).
