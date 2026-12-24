# Yosan v2 assets: slice A6, the Google Sheet (design)

**Status:** settled 2026-12-14, one section at a time; the preview was checked in Google Sheets,
and the template was written through the Sheets API the same day (section 5).
What came before, and what's settled, is in `assets-google-sheet.md`. Planning only: no
app code is written until the whole design is agreed.

Sections:
1. Connecting the sheet
2. The two tabs
3. The write queue
4. Data and privacy
5. Google Cloud setup
6. D62
7. Done when, and slices

## 1. Connecting the sheet (settled 2026-12-14)

**Two opt-ins, one after the other.**
- **Assets first.** Nothing about the sheet shows until assets are on (D51). With
  assets off there's no card, no steps and no record.
- **Then the sheet, as its own opt-in** (D49). It has a short notice in id, en and ja,
  with its own version and a row in `feature_choices` (a new feature, `google_sheet`).
  The notice says:
  - what's written: names, amounts, values and dates;
  - that the sheet sits in the person's own Google account, under Google's terms;
  - that anyone they share the sheet with sees it;
  - that disconnecting stops the updates but doesn't delete the sheet, which is theirs.
- **Agreeing creates nothing.** Yosan never makes a sheet. The person makes an empty one
  and hands it over; Yosan builds its tabs only once that sheet passes every check
  below.

**Both channels.** Connecting works on the web (the Google Sheet's own page, with its
own menu button and a row on the Aset page leading to it; moved off Account by
Arthur's decision of 2026-12-17) and on Telegram (`/sheet`). Both use the same steps, the same code and the same
checks.

**The steps:**
1. Make an empty sheet: a link to `sheets.new`.
2. Share it as **Editor** with Yosan's service account address. The web has a copy
   button; Telegram shows it in monospace, so a tap copies it.
3. Type the code in cell A1, for example `7KQ4MX`: 6 characters with no look-alikes
   (no 0/O or 1/I). It lasts 30 minutes, and each person has one live code, the same
   on both channels.
4. Paste the sheet's link: on the web, then **Periksa**; on Telegram, as the next
   message.

**`/sheet` on Telegram:**

| State | What `/sheet` shows |
|---|---|
| Assets off | "Switch on assets first", with a button to `/aset` |
| Assets on, sheet not agreed | The sheet notice and a switch, like `/aset`'s |
| Agreed, no sheet | The steps, then "Send me the sheet's link here"; the bot waits 30 minutes, as it waits for a new kind's name |
| Connected | The sheet's link, "Updated 14 Dec 10:32", **🔄 Perbarui sekarang** and **Putuskan** |

**The checks, in this order.** A failure stops there and says what to do. On Telegram
each failure has a **🔁 Coba lagi** button that checks the same link again, so the
person fixes the sharing in Google and taps it.

| Check | What the person sees |
|---|---|
| The link is a Sheets link (no call to Google) | "That isn't a Google Sheets link. Copy it from the sheet's address bar." |
| Yosan can open it | "Yosan can't open that sheet. Share it as **Editor** with `<address>`, or check the link." Google answers the same for deleted and not shared, so one message covers both. |
| A1 matches the code, ignoring case and spaces | "Cell A1 says something else. Type `7KQ4MX` in A1 of the first tab, then check again." The code comes **before** emptiness, so a sheet that isn't theirs tells them nothing about what's in it. |
| The sheet is empty: one tab, nothing but A1 | "This sheet already has things in it. Yosan only fills an empty sheet, so nothing of yours is overwritten. Make a new one at sheets.new." |
| Building the tabs works (the first write) | "The sheet is shared as Viewer. Change it to **Editor**, then check again." |
| The code is still live | "That code has expired. Here's a new one: …" |
| Google answers | "Google didn't answer. Try again in a minute." |
| At most 10 checks an hour, both channels together (each costs two reads) | "Too many tries. Wait a little and try again." |

**On success,** Yosan copies the two tabs in from the template for the person's theme
(section 2), removes the empty tab, fills them, and keeps each tab's internal id, so it
finds its tabs even if the person renames them. The web card turns to **Connected**
("Buka sheet", the last update time, **Bahasa sheet**, **Perbarui sekarang**,
**Putuskan**), and Telegram says "✅ Sheet connected" with a button to open it.

**One sheet per person, as a rule.** Nobody has two: the database allows one connection
per person (unique on the person). Once connected, the steps give way to **Ganti sheet**
("replace the sheet") on the web card and on `/sheet`. Replacing needs a new empty sheet
and passes every check above, with a new code; the current sheet keeps being written
until the new one passes. Yosan then stops writing to the old one, writes its "stopped"
line on it (section 4) and leaves the rest as it is, and says so before replacing.

**What goes wrong later** (lost access, a deleted sheet) shows on the web card, and the
bot sends one message, since someone who only uses Telegram never sees the card
(section 3).

## 2. The two tabs (settled 2026-12-14)

**For both tabs:**
- **The sheet keeps its own language** (id, en or ja). It's set from the person's
  language when the sheet is connected, and changes only on purpose, with **Bahasa
  sheet** on the web card and on `/sheet`. Changing Yosan's language leaves the sheet
  as it is, so it never switches without being asked.
- **Tab names, headers and kind names follow the sheet's language.** Kind names
  come from the bot's list (`FIXED_KIND_NAMES`), so the sheet says what `/aset` says. A
  custom kind (D61) shows its own name.
- **The value column follows the home currency** (D39): "Nilai (Rp)" or "Nilai (¥)",
  the symbol taken from the currency's data, never typed into the code.
- **Every cell is written with its type:** text as text, numbers as numbers, dates as
  dates, formulas as formulas. Google never parses what Yosan writes, so a holding
  named `=IMPORTXML(…)` stays plain text and can't run in the person's sheet.
- **The totals can't disagree with Yosan.** Each row's value comes from the worth
  function (D54), whose totals are the sum of the rounded lines, so a `SUMIF` over the
  rows gives the same number.
- **Both tabs are rewritten in full at every update,** in one request (section 3). A
  new sheet language, a new kind, a new theme or a closed holding is simply right at the
  next update.

### The look: three templates mixed, in the person's theme

- **The layout** mixes three templates Arthur picked (no charts yet): a financial
  statement's two side-by-side blocks with dark header bands, light sub-bands and tinted
  value columns; a budget's big title; and a "financial vision" sheet's coloured step
  headings. The preview (section 7) shows it.
- **The colours are the person's theme:** MOT, DUN, DDO or FF4, light mode. The theme
  lives in each browser today (`web/src/lib/preferences.ts`), so the sheet keeps its own
  copy: `sheet_connections.theme`, set from the browser's theme when connecting on the
  web, FF4 (the default) when connecting on Telegram, and changed whenever the person
  picks a theme on Account. A change copies the new theme's tabs in place of the old
  ones (keeping their new ids), so the logo changes with the colours.
- **One table, no copies.** `web/scripts/make_themes.py` also writes the sheet's tokens
  (page, card, sunk, line, ink, muted, brand, ledge, on_brand, on_brand_muted, accent,
  on_accent) to one file Yosan reads, and a test checks the sheet's colour pairings
  against WCAG AA, as the web's are.
- **Yosan's logo, top left,** is the theme's own mark (`favicon-<theme>.svg`), as a
  picture over the cells. The Sheets API can't place one, but copying a tab carries it
  along, so Yosan keeps **one template spreadsheet per theme** (the preview, imported;
  section 5) and copies its two tabs into the person's sheet. `=IMAGE()` was tested
  and dropped: Google shows `#REF!` until the sheet's owner clicks "Allow access" in a
  desktop browser, so every new sheet would open with an error.
- **Nothing is cut off:** titles stay on one line, with their columns made wide enough;
  free text (kind names, names, descriptions, Yosan's notes) wraps, and its row grows.
- **Everything lines up:** every cell is centred top to bottom. Column titles sit in the
  middle; everything else on the left, numbers, money, percentages and dates included. No indents,
  since Google Sheets has none. The ✏️ goes after a title's name.
- **Columns fit:** each column is as wide as its title or its longest entry, from 12 to
  about 40 characters; past that, an entry wraps (a title never does). Yosan sizes them on each full rewrite.
- **The spreadsheet's locale** follows the sheet's language (`in_ID`, `en_US`,
  `ja_JP`), so numbers and dates read as they expect: Rp1.250.000 in Indonesian.
  Switching it converts the formulas and the number formats by itself; only the words
  need Yosan's rewrite.

**Written so it can't drift** (found in the API test, section 5):
- **Formulas use the locale's separator:** `;` in Indonesian, whose decimal mark is the
  comma, and `,` in English and Japanese. Google reads a formula in the sheet's locale,
  so a `,` formula fails in an Indonesian sheet. Each update sets the locale first, in
  the same request, so a locale changed in File → Settings is put back.
- **No translated word inside a formula.** A formula that needs a word (a side, a kind)
  points at the cell that holds it, so the formulas can't look for a word the sheet no
  longer uses.
- **Colours on every range.** The spreadsheet's default text colour isn't applied to
  cells, so each range Yosan writes carries its own.

### Tab "Aset & Hutang" (en "Assets & Debts", ja "資産と負債")

Rows 1 to 3 are the logo, the title and the update time. Row 4 is the header, in a dark
band, frozen with the first two columns, with a filter. Then one row per holding, in
banded rows with the Nilai column tinted: owned first, then owed (its side in the
accent colour), each by kind and then name; a closed holding is greyed and italic. ✏️
marks a column the person may change (see "Edits in the sheet" below).

| Col | id | en | ja | From Yosan |
|---|---|---|---|---|
| A | ✏️ Jenis | Kind | 種類 | the kind's name, or the custom kind's name; a dropdown of the person's kinds for that side |
| B | ✏️ Nama | Name | 名前 | `name` |
| C | ✏️ Keterangan | Description | 説明 | the person's own description ("tanah di Bogor, 200 m², warisan"); new, see below |
| D | Dimiliki/Utang | Owned/Owed | 区分 | `side`: Dimiliki or Utang (資産 or 負債) |
| E | ✏️ Jumlah | Amount | 数量 | today's amount in whole units, formatted for its unit (2.5 g, USD 1,050.00) |
| F | Satuan | Unit | 単位 | `unit`: gram, IDR, USD, … |
| G | Nilai (Rp) | Value (Rp) | 評価額 (¥) | the line's value in the home currency; blank with no price yet, and for a closed holding, so `SUMIF` skips it |
| H | Harga | Price | 単価 | the rate used for a foreign currency (Frankfurter or the CC0 backup); **always blank for gold and silver** (goldprice.dev's terms); blank when no rate is needed |
| I | Tanggal harga | Price date | 価格日 | the day of the price or rate used, gold and silver included (a date passes on no price) |
| J | ✏️ Laju/tahun (%) | Rate/yr (%) | 年率 (%) | the person's own yearly rate (AS21). Not "Bunga" as in the template: Yosan keeps no interest |
| K | ✏️ Harga beli | Purchase price | 購入価格 | `purchase_price`, formatted in its own currency |
| L | ✏️ Tanggal beli | Purchase date | 購入日 | `purchase_on` |
| M | Ditambahkan | Added | 追加日 | `added_on` |
| N | ✏️ Ditutup | Closed | 終了日 | `closed_on`, with a date picker. Closed holdings stay on the tab (AS8) |
| O | Catatan Yosan | Yosan's note | Yosanの注記 | "perkiraan (+8%/thn)", "harga 4 hari lalu", "belum ada harga", or blank |
| P | (hidden) | | | a short row key such as `h7`, never an internal id, so Yosan knows each row after the person sorts |
| Q | (hidden) | | | the row's liquid group word, "LIKUID" or "NON-LIKUID", blank for what is owed; the summary's kind rows match it (D103) |

Columns Yosan works out (D, F to I, M, O, P, Q) are protected with Google's "warning only"
setting: editing one asks first.

**The description is a new field on a holding,** not only a sheet column:
- It's kept with the holding, at most 500 characters, and passes the sensitive-number
  check (rule 5), like the name. Plate and certificate numbers still aren't kept (AS3).
- It's set on the web's Add form and drawer and with ✏️ on Telegram, and goes in the
  export.
- **It isn't sent to the model by Ask**, so the assets notice stays true (it names what
  Ask sends). Including it later would be a notice change under D49.

### Tab "Ringkasan" (en "Summary", ja "概要")

- **The top:** the logo; the title; "Diperbarui oleh Yosan: 14 Des 2026 10:32" in the
  person's time zone (D43); and "Ubah aset lewat Telegram atau web. Perubahan di sheet
  perlu ✅ dulu."
- **Two blocks side by side,** as in the statement template:
  - **ASET** (the brand colour): a LIKUID sub-band (cash, savings, e-wallet, foreign
    currency), then NON-LIKUID (every other owned kind, custom kinds included), then
    TOTAL ASET;
  - **UTANG** (the accent colour): its kinds, then TOTAL UTANG.
  - Each kind row is Jenis, Nilai and Porsi. Nilai is
    `=SUMIFS('Aset & Hutang'!G:G; …!A:A; kind; …!D:D; side)`, with the side because
    Lainnya can be on both; kind and side point at cells holding the words (the row's
    Jenis, and a hidden cell per side). Porsi is the share of its block's total. Only
    kinds the person holds are listed.
- **KEKAYAAN BERSIH,** in a dark box under UTANG: TOTAL ASET minus TOTAL UTANG. Its
  figure stays at 12 pt: at 14 pt Google grows the row, which stretches the ASET row
  beside it.
- **Indikator,** under ASET with a coloured heading, from the template, as figures only,
  with no "sehat" or "bahaya" labels or thresholds, since that would be advice (D56); a
  small line says "Angka saja, bukan saran.":
  - **Rasio utang terhadap aset:** `=IFERROR(owed/owned, 0)`.
  - **Porsi aset likuid:** cash, savings, e-wallet and foreign currency as a share of
    what's owned: the LIKUID rows' sum over TOTAL ASET, so no kind name is typed. The
    line names the four kinds; custom kinds are left out, since Yosan can't know if
    they're liquid.
- **The footer:** "Tidak termasuk: N aset belum ada harga" when N > 0; "Harga emas &
  perak: goldprice.dev" with its link (D53); "Kurs: Frankfurter".
- **Later:** a third tab, Riwayat, with month-end net worth.

### Edits in the sheet: read before every write

Changes are meant to go through Telegram and the web. The sheet accepts them too, as
cards to confirm, so a sheet edit is never trusted without ✅ and never lost.

**Which columns:** what the web's drawer can change, through the same checks: Jenis,
Nama, Keterangan, Jumlah (a new dated amount, never an overwrite, AS6), Laju/tahun,
Harga beli, Tanggal beli and Ditutup. Side and unit can't change, as in the drawer.
New rows the person types and rows they delete are ignored; a deleted row comes back at
the next update.

**Every update, for one person:**
1. **Read** the hidden key and the ✏️ columns of "Aset & Hutang", in one request, finding
   the tab by its id. Values are read raw (`UNFORMATTED_VALUE`), never as shown, so the
   locale can't change them: "1.000" is a thousand in Indonesian but 1 in English.
2. **Compare three ways per cell:** the sheet now, what Yosan last wrote there, and
   Yosan's database now. "Last written" is a small record per sheet row (its key, the
   holding, the ✏️ values written). Without it, Yosan couldn't tell a sheet edit from a
   change made on the web since the last write.

   | Sheet vs last written | Database vs last written | Meaning | What Yosan does |
   |---|---|---|---|
   | same | same | nothing changed | write as usual |
   | same | changed | changed on Telegram or the web | write the new value |
   | changed | same | **edited in the sheet** | check it, send a card |
   | changed | changed | changed in both | **Telegram or the web wins**; the card says the sheet edit wasn't used, and why |

3. **Check each sheet edit** with the drawer's rules (a rate from −50% to +50%, a kind
   from their list, no card numbers, an amount of 0 or more, a closing date not before
   the holding was added). One that fails is listed on the card as not used, with the
   reason.
4. **One card per holding,** on Telegram and on the web card: "Tanah Bogor, dari sheet:
   laju 5% → 8%/thn ✅ ❌". A card already waiting with the same value isn't sent again.
5. **Write** both tabs, except the edited cells: they stay as typed, yellow, with
   "menunggu ✅ di Telegram", so nothing is lost while the card waits.
6. **✅ saves** through the drawer's own code, which queues the next update. **❌ puts
   the old value back** at the next write.

The automatic read is the 6-hourly price refresh and every update after a save;
"Ambil perubahan dari sheet" on `/sheet` and the web card reads at once.

**This reopens "writes only"** (2026-12-13): Yosan now also reads the ✏️ columns and the
hidden key, at each update. D62 records it, and the sheet notice says so. It's built as
its own slice after the sheet itself (section 7).

## 3. The write queue (settled 2026-12-14)

**Google's limit** ([Sheets API limits](https://developers.google.com/workspace/sheets/api/limits),
read 2026-12-14): 300 writes a minute per project, but **60 a minute per user per
project**, and the service account is one user. So 60 writes a minute is the ceiling;
reads have their own 60. There's no daily cap, the API costs nothing, and going over
costs nothing either: Google answers 429 and the request can be tried again.

**What starts an update:**
- **A database trigger,** like the answer cache's (migration 0035). Any change to a
  person's holdings, amounts or kinds, their home currency or time zone, or the sheet's
  language or theme, makes their sheet due **30 seconds** later. Each further change
  pushes that back, so edits in a row become one write, but a change never waits more
  than **2 minutes**.
  Being a trigger, no save path can forget it.
- **The price refresh:** after `ava fetch-prices`, every connected sheet is queued,
  **spread at about 40 a minute**, so saves still get through meanwhile.
- **Perbarui sekarang** is due at once.
- **Nothing new, nothing sent:** if the rendered tabs hash the same as the last write,
  the write is skipped (someone with only rupiah holdings gets no write at a price
  refresh).

**Who writes:**
- **A loop in Yosan's API process,** like the bot's reminder loop: no new container.
- **The queue is a Postgres table,** so a restart loses nothing; a Postgres advisory lock
  keeps it to one loop.
- **Only Yosan's API holds the Google key.** The bot and the web ask Yosan.
- **It paces itself** at 50 writes and 50 reads a minute, under Google's 60.

**One update is one request:** a `batchUpdate` that gives the two tabs their names back
if the person renamed them, rewrites both, and clears leftover rows. Google applies it
all or nothing ([batchUpdate](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets/batchUpdate)),
so a half-written sheet can't happen. Edits in the sheet (section 2) add one read
before it.

**When Google says no:**

| What happens | What Yosan does | What the person sees |
|---|---|---|
| Busy (429), Google's own error (5xx), or no answer | Back in the queue, **tried again in 1 minute**. A 429 also pauses the whole loop for that minute, as the limit is shared. After 10 failures in a row, every 15 minutes. | Nothing at first; after 24 hours of failing, the card says "Google isn't answering; Yosan keeps trying" |
| **Not found (404):** deleted, or no longer shared at all; Google doesn't say which ([Drive errors](https://developers.google.com/workspace/drive/api/guides/handle-errors)) | Stop | **One** Telegram message and the card: "Yosan can't open your sheet any more. It may have been deleted or unshared. Share it again as Editor and tap 🔁 Coba lagi, or connect a new one." |
| **No edit access (403):** changed to Viewer | Stop | The same, with "change it back to Editor" |
| One of Yosan's tabs was deleted | Copy it in again from the template and rewrite | Nothing: it's back |
| Yosan's own mistake (400) | No retry; that person's updates pause and the admin is alerted. Google names the failing change (`requests[n]`), and Proses Yosan records it | "Yosan couldn't update your sheet. We've been told." |
| No access for 30 days | Disconnect, delete the record of the sheet, say so once | "Your sheet was disconnected after 30 days without access." |

**The retries are the queue's own,** so no retry library is needed. Google's key is signed
with `google-auth`, and requests go through `httpx`, which Yosan already uses (options in
D62).

**What the operator sees.** The operator can't open anyone's sheet and has no way to:
- **No link anywhere.** The sheet's id is sealed with the person's own key (as files
  are, `crypto.py`), never shown on the Admin page or Proses Yosan, and never logged.
- **For fixing bugs, sheet work shows in Proses Yosan like any other request** (D33):
  each connect check, update and sheet edit read is a recorded request with its steps,
  timings, rows written, Google's answer and the error kind.
- **In full under the same rule as entries** (D33's addendum: people who accepted v3 or
  later): what changed and the card it made ("Tanah Bogor: laju 5% → 8%/thn, saved").
  Everyone else's show as metadata only. Never the sheet itself.
- **Counts for the watcher:** sheets connected, updates done and failed by error kind,
  the queue's length and its oldest wait. Alerts on any 400, and on an update waiting more
  than an hour.

**How far it goes:** at 40 a minute, a refresh reaches about 14,000 sheets in its 6
hours. Past that, more quota can be asked for, free.

## 4. Data and privacy (settled 2026-12-14)

**What's stored,** all new, all the person's own, behind row-level security:

| Table | What it holds | Why |
|---|---|---|
| `sheet_connections` | the sheet id, **sealed with the person's key** (as files are, `crypto.py`); the two tab ids; the sheet's theme and language; the status (connected, lost, paused); when connected, last written and lost; a hash of the last write | to write to the right sheet, and skip a write that changes nothing |
| `sheet_link_codes` | a **hash** of the A1 code, when it expires, how many tries | to check A1 without keeping the code |
| `sheet_updates` | when the update is due, the tries, the last error kind | the queue |
| `sheet_rows` (A6b) | each row key, its holding, and a **keyed hash** of each ✏️ value last written | the three-way compare only needs "equal or not", so no names or amounts are copied |
| `feature_choices` | the sheet's on and off choices, with the notice version, channel and time (D49, D51) | the record of consent |

Sheet edits become drafts in `holding_drafts`, marked as coming from the sheet.

**What's read is never kept.** The emptiness check reads the first tab; A6b reads the ✏️
columns. The values are compared and dropped: never stored, logged or traced. A test
checks that no span holds a sheet id or a cell value (D26).

**Only the spreadsheets scope.** Yosan asks Google for `spreadsheets` and nothing else, no
Drive access, so its code can't list the files shared with the service account; it opens
only a sheet whose id it holds. Anyone can share a sheet with the address, since it's
shown to everyone who connects; Yosan ignores what it wasn't given a link to.

**The link is never fetched.** Yosan takes the id out of
`docs.google.com/spreadsheets/d/<id>` and checks its characters. It never opens a pasted
URL, so a link can't make the server call anywhere else.

**For people only,** like assets (D51). Businesses don't get a sheet.

**The key is a secret:**
- **It lives apart from `.env`,** which every app container reads. Only Yosan's API (the
  `ava` service) gets it, as only the database and the jobs read `owner.env` (D38).
  Section 5 has how.
- Never in chat, a commit or a log. With no key, Yosan starts without the sheet feature
  and says why ("GOOGLE_SHEETS_KEY_FILE is not set: see docs/deploy.md, Google Sheet").
- **The Mac has its own service account,** `yosan-sheets-dev`, used only with test
  sheets, so a key on the laptop can never touch anyone's real sheet.
- **Rotated yearly,** or at once if it may have leaked: a new key, deployed, then the old
  one disabled and deleted at Google.

**Switching off** (Putuskan, or the sheet's switch):
- Writes stop at once. The connection, its queue row, codes and row hashes are deleted,
  and an "off" row goes in `feature_choices`.
- **One last line on Ringkasan:** "Yosan berhenti memperbarui sheet ini pada 14 Des
  2026", so old numbers aren't taken for current ones.
- **The sheet stays in their Drive, untouched.** With the spreadsheets scope Yosan can't
  remove its own access, so the message says "Remove Yosan from Share to end its access
  too."

**Assets off, and deleting holdings (D57):**
- Switching assets off disconnects the sheet too: the sheet needs assets on.
- D57's first step adds: "Your Google Sheet stays in your Drive. Yosan doesn't delete
  it; delete it yourself if you want it gone."
- **Yosan never empties or deletes anything in a person's sheet.** It's their copy, like
  a downloaded export.

**"Delete my data"** removes all of the above with the person. Deleting their key makes
the sealed sheet id unreadable, backups included.

**After a restore (rule 9):** switching the sheet, Catatan or assets off adds
`choice:<feature>:<user_id>:<when>` to the deletion list (older lists hold
`sheet:<user_id>:<when>`), and `ava deletions-reapply` switches each off again when the
restored choice is an "on" from before then, so a restored backup can't start writing to a
sheet, or Catatan tabs, someone switched off. The restore drill checks it.

**Housekeeping:** expired A1 codes go in the daily purge. Perbarui sekarang works at most
once a minute per person, so one person can't use up the shared quota.

**The export** gets one line: whether a sheet is connected, its link and since when.

**The pipeline** (A5, now after A6): three new request kinds (sheet check, update, edit
read) with outcomes and error kinds, as counts. Never a sheet id, name or value.

**No new agreement.** Agreement v5 already names "a spreadsheet in a service they
connect" as an optional feature (D49); the sheet's own notice is the opt-in.

## 5. Google Cloud setup (settled 2026-12-14; done when A6a starts)

**The key stays a file.** It's never pasted into an env file: Docker Compose's
`secrets:` gives it read-only to the `ava` service alone, at
`/run/secrets/google-sheets-key`, and `GOOGLE_SHEETS_KEY_FILE` in that service's
environment points there. The bot and the web never see it.

**Arthur, on his Mac, signed in to his own Google account (about 10 minutes).** First,
2-step verification on that account, if it isn't on: it owns the key.

1. **Project:** console.cloud.google.com → the project picker → **New project** → name
   `yosan-sheets`, Organization **No organization** → **Create**. No billing account:
   the Sheets API is free.
2. **The API:** in `yosan-sheets`, **APIs & Services → Library** → "Google Sheets API" →
   **Enable**. The Drive API stays off.
3. **The production service account:** **IAM & Admin → Service accounts → Create
   service account** → name `yosan-sheets` → **Create and continue** → **no roles** (it
   only gets the sheets people share with it) → **Done**.
4. **Its key:** the account → **Keys** → **Add key → Create new key → JSON → Create**.
   A file downloads. If Google says a policy blocks key creation, stop and say so: with
   no organization it shouldn't, but Google's docs don't say either way.
5. **The dev service account:** steps 3 and 4 again, named `yosan-sheets-dev`. Its key
   goes to `~/.config/yosan/google-sheets-dev-key.json`, outside every repo, and the
   local `.env` gets `GOOGLE_SHEETS_KEY_FILE=` with that path. It's used only with test
   sheets.
6. **The production key to the server,** through the server session: it gives one
   `scp` command into `ops/deploy/secrets/` and a `chmod 600`. The file's contents are
   never in a chat; only the command is. That folder is gitignored, checked with
   `git check-ignore`.
7. **Clean up:** delete the key from Downloads and empty the Bin.
8. **A reminder** to rotate it in a year.
9. **The four templates** (about 5 minutes): `make_sheet_preview.py <theme> --template`
   writes each theme's xlsx, with the logo and no values; in Drive, **New → File upload**,
   then **File → Save as Google Sheets**, so the template is a native sheet. Share each with
   both service accounts as **Viewer**; their ids go in Yosan's settings. *Amended
   2026-12-17:* templates hold no made-up data. They did at first, and a person saw it in
   their new sheet; connecting now also fills the tabs before it says "Connected".

**Never needed:** an OAuth consent screen, app verification or a Workspace admin. The
console may suggest them; they're for signing people in, which Yosan doesn't do.

**Rotating:** a new key (step 4) → to the server as in step 6 → restart `ava` → disable
the old key in the console, wait a day, delete it.

### Checked against Google's docs (2026-12-14)

| Claim | Source | Status |
|---|---|---|
| 60 writes and 60 reads a minute per user, 300 per project; no daily cap; free | [Sheets API limits](https://developers.google.com/workspace/sheets/api/limits) | ✅ |
| On 429, retry with backoff (Google suggests up to 32 or 64 s; the queue waits a minute) | same page | ✅ |
| A batch counts as one request and applies all or nothing | same page; [batchUpdate](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets/batchUpdate) | ✅ |
| Up to 10 keys per service account; keys never expire unless a policy says so | [Create and delete keys](https://cloud.google.com/iam/docs/keys-create-delete) | ✅ |
| Avoid keys where possible; keep them apart from code; rotate; disable before deleting | [Key best practices](https://cloud.google.com/iam/docs/best-practices-for-managing-service-account-keys) | ✅. Avoiding a key isn't possible: the server isn't on Google Cloud, so keyless sign-in has nothing to attach to. |
| Key creation is blocked by default in organizations made after 3 May 2024 | Create and delete keys | ✅ for organizations; ⚠️ not stated for no organization: check at step 4 |
| 404 is deleted **or** no access; 403 is no write access | [Drive API errors](https://developers.google.com/workspace/drive/api/guides/handle-errors) | ✅ for Drive; ⚠️ Sheets' own error page was gone, so test it in A6a |
| `drive.file` doesn't reach a sheet shared by email with a service account | [Sheets scopes](https://developers.google.com/workspace/sheets/api/scopes) | ⚠️ not stated for service accounts; `spreadsheets` certainly works, so it's used |
| Up to 20 million cells in a spreadsheet | [Drive file limits](https://support.google.com/drive/answer/37603) | ✅; 100 holdings × 16 columns is far below |

The ⚠️ rows are checks in A6a's "done when" (section 7).

### Tested through the Sheets API (2026-12-14)

The preview was written into a fresh sheet with `batchUpdate`, as Yosan will, with
made-up data:

| What | Result |
|---|---|
| Values, colours, banding, borders, the filter, the dropdown, the hidden column, the yellow pending cell, warning-only protection | ✅ as in the preview |
| Locale `in_ID` | ✅ Rp2.500.000, USD 1.000,00, 13 Des 2026, 48,0% |
| The totals | ✅ Rp532.000.000 owned, Rp255.200.000 owed, Rp276.800.000 net, 48,0%, 12,1% |
| Formulas written with `,` in an `in_ID` sheet | ❌ parse error; with `;` ✅ |
| `=IMAGE()` logo | ❌ `#REF!` until the owner allows outside data in a desktop browser |
| A tab copied from another spreadsheet (`sheets.copyTo`) | ✅ its logo picture comes along; the copy is named "Salinan dari …", so Yosan renames it |
| Switching the locale to `en_US` | ✅ formulas switch to `,` and formats to Rp2,500,000 by themselves; words stay as written |
| Renaming a tab | ✅ formulas pointing at it follow the new name |
| The spreadsheet's default text colour | ❌ not applied to cells: set per range |
| Field masks | plain paths only (`userEnteredFormat.textFormat.bold`); one bad mask rejects the whole batch |
| Payload size | per-cell formats for the whole tab passed 300,000 characters; formats per range keep it small |

## 6. D62 (settled 2026-12-14)

The decision and the options it beat are D62 in `phase-5-decisions.md`.

## 7. Done when, and slices (settled 2026-12-14)

### The preview first, instead of boards

Before any code, the sheet itself is written as a preview: both tabs in the look above,
the logo, the real formulas, the formats, a closed holding, a custom kind, the hidden key
column and one A6b pending edit, all with made-up holdings. It's
`docs/planning/sheet-preview/yosan-sheet-preview.xlsx` (FF4), written by
`make_sheet_preview.py` beside it, which reads the colours from the web's theme table and
writes any of the four themes (`make_sheet_preview.py mot`); only FF4's is kept. Arthur checks it (Google Sheets, File, Import), and
then it goes to the Yosan session as the reference the build matches, as boards are for
the web (D58). The web card and the bot's messages reuse existing components, so they
get no boards, as in D61.

The preview's formulas were checked with pycel: owned Rp532,000,000, owed
Rp255,200,000, net Rp276,800,000, debt ratio 48.0%, liquid share 12.1%, the closed
holding left out, all as worked out by hand.

### Two slices, before A5

| Slice | What it holds |
|---|---|
| **A6a: the sheet as a view** | Arthur's Google Cloud setup (section 5); the Keterangan field (database, web form and drawer, ✏️ on Telegram, export); the sheet notice and switch; connecting on the web and by `/sheet` with every check; building and writing both tabs to match the preview; the queue, the trigger and the refresh spread; the error states and messages; switching off, assets off, D57, "delete my data" and the deletion-list line; the export line; Proses Yosan's sheet requests; `docs/guide.md` and `docs/deploy.md` |
| **A6b: sheet edits as cards** | the ✏️ columns, the hidden row key and the warning-only protection; the read before each write and the three-way compare; `sheet_rows`; the cards, the yellow pending cells, ✅ and ❌; "Ambil perubahan dari sheet" |

A6a is likely past 500 lines of code; its PR says why (the connect flow, the queue and the
tabs don't work apart). If it nears 1,500, Keterangan goes first, as its own commit.

### A6a is done when

1. **Connecting, scripted against a real test sheet** with the dev service account:
   assets on → the sheet notice → connected on the web. Each refusal shows its own
   message: not a Sheets link, not shared, wrong code, not empty, Viewer, an expired
   code, the 11th try in an hour. On Telegram: `/sheet` → link → not shared → shared → 🔁
   Coba lagi → connected. Ganti sheet replaces only once the new one passes, and the
   old one gets its "stopped" line.
2. **The numbers match:** for A1's synthetic portfolios, the sheet's net worth and each
   kind's total equal the worth function with **0 difference**, in id, en and ja, with
   rupiah and yen homes. Every gold and silver row has a blank Harga; a name starting
   with `=` stays text. The built sheet matches the preview's layout.
3. **The queue keeps its word:** 20 saves in 10 seconds make **1** write; a save shows in
   the sheet within **2.5 minutes**; a refresh of many sheets never passes **50 writes
   in any minute** (a fake clock and a fake Google); a 429 is tried again after 1
   minute; a restart mid-queue loses nothing.
4. **Errors, on a real sheet:** unsharing sends **one** Telegram message, and sharing
   again with Coba lagi resumes; a deleted Yosan tab comes back; renamed tabs get their
   names back and the formulas still work; a new sheet shows its logo with no "Allow
   access"; changing Yosan's language leaves the sheet alone, and Bahasa sheet
   rewrites it in one write; a locale changed by hand is put back and the formulas still
   work. **The ⚠️ checks of section 5 are settled:** what a deleted, trashed, unshared and Viewer sheet return, and that key creation
   worked with no organization.
5. **Privacy:** no span or log holds a sheet id or a cell value; the id is sealed in the
   database; no admin page shows a link; switching off deletes the rows; **the restore
   drill leaves 0 connections** for someone who disconnected; "delete my data" leaves 0
   sheet rows; Keterangan is in nothing Ask sends.
6. **The usual:** lint with the complexity rules, types and tests pass; `docs/guide.md`
   gets "The flow of the Google Sheet" and its glossary terms; `docs/deploy.md` gets the
   key steps.

### A6b is done when

1. Each row of the three-way table has a test, "changed in both" included (Telegram or
   the web wins, and the card says why).
2. An edit in each ✏️ column makes one card per holding; ✅ saves through the drawer's
   code, ❌ puts the old value back.
3. Bad edits are listed as not used, with the reason: a rate of 80%, an unknown kind, a
   card number in a name.
4. **The trap test:** an edit waiting for ✅ survives a price-refresh write, and its cell
   stays yellow.
5. Rows are matched by key after sorting and filtering; typed rows are ignored; deleted
   rows come back.
6. Reads stay under 50 a minute, and the database holds no cell value, only hashes.

### Then

When the design is agreed, it's handed to the Yosan session, which builds A6a then A6b.
