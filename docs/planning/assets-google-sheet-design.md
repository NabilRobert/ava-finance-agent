# Yosan v2 assets: slice A6, the Google Sheet (design)

**Status:** being settled with Arthur, one section at a time (started 2026-12-14).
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

**Both channels.** Connecting works on the web (a "Google Sheet" card on the Account
page) and on Telegram (`/sheet`). Both use the same steps, the same code and the same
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

**On success,** Yosan builds the two tabs over the empty one, fills them, and keeps each
tab's internal id, so it finds its tabs even if the person renames them. The web card
turns to **Connected** ("Buka sheet", the last update time, **Perbarui sekarang**,
**Putuskan**), and Telegram says "✅ Sheet connected" with a button to open it.

**One sheet per person.** Connecting another replaces it: Yosan stops writing to the old
one and leaves it as it is, and says so before replacing.

**What goes wrong later** (lost access, a deleted sheet) shows on the web card, and the
bot sends one message, since someone who only uses Telegram never sees the card
(section 3).
