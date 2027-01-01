# The flow on Telegram: from "kopi 35rb" to a saved entry

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

The bot (`src/bot/`) is a client of Yosan's API, like the web app; it holds the
Telegram token and the caller key, never a model or database key. Both use
the same client, `src/ava_client`.

```mermaid
flowchart TD
    msg[Telegram message] --> who["src/bot/people.py: approved_user"]
    who -- agreement not accepted --> terms["src/bot/agreement.py: show_agreement<br/>summary + Accept / Decline"]
    terms -- Accept, new account --> admin["notice to the admin only, with Block<br/>src/bot/decisions.py"]
    who -- blocked --> silent[no reply]
    who -- approved --> draft["POST /v1/entries/drafts (src/ava/entries/drafts.py)"]
    draft -- draft --> buttons["draft card: Save / Change amount / Change category / Change name / Don't save"]
    buttons -- a change --> change["PATCH /v1/entries/drafts/{id} (src/ava/entries/draft_changes.py)<br/>nothing saved: the card again"]
    change --> buttons
    buttons -- ✅ --> confirm["POST .../confirm (src/ava/entries/confirm.py): the entry is saved"]
    confirm -- photo waiting --> attach["POST /v1/attachments"]
    draft -- not an entry --> ask["POST /v1/questions, streamed (src/bot/answers.py)"]
```

Everything the bot says to a person is in their Telegram's language (D41):
`src/bot/replies.py: lines_for` reads the update's `language_code`
(`src/bot/language.py`) and picks the Japanese, Indonesian or English record of
lines (`src/bot/lines_ja.py`, `lines_id.py`, `lines_en.py`). Nothing is stored
for it. A question Yosan won't answer because of its language gets
`other_language` (`src/bot/answers.py: _final_text`).

1. **Who is writing** (`src/bot/people.py: approved_user`): every message asks
   Yosan for the user behind the Telegram account (`POST /v1/people/telegram`).
   Anyone who hasn't accepted the newest agreement sees its summary first,
   with Accept and Decline (`src/bot/agreement.py: show_agreement`, D35), and above it, once
   plans have a start day, the free month and where the price is (D160); Yosan
   keeps nothing about a newcomer until they tap Accept
   (`src/bot/buttons.py: on_accept`). Accepting registers them and lets them in at
   once (open sign-up, D78), and the bot tells the admin, only the admin, with a
   Block button (`src/bot/decisions.py: tell_admin_of_newcomer`); a blocked person
   gets no reply at all. The handlers only an approved person
   may reach (messages, photos, `/help`, `/web`, `/new`, `/summary`, a draft's
   buttons) sit on a router from `src/bot/approval.py`, whose middleware runs
   `approved_user` once after a handler's filters have picked it: one reply that
   says why, and no second handler tries. `/start`, `/delete`, `/undo` and the
   agreement and setup buttons stay outside it.
   `/help` and `/web` also say Yosan is on WhatsApp too, with its chat link, while a
   number is set (D111): `src/bot/whatsapp_connect.py: read_connection` reads the
   person's WhatsApp once, and `whatsapp_too` builds the line from Ava's `chat_link`,
   adding "connect it first" for someone not connected yet. If Ava can't be reached the
   reply still goes, without the line. Lines: `whatsapp_too`,
   `whatsapp_connect_first_help` and `whatsapp_connect_first_web` in `bot/lines_*.py`.
2. **A message** (`src/bot/handlers.py: on_text`) goes to Yosan as a draft. The
   rules (`src/ava/parsing`) read the amount (see "Inside the rules" below);
   the bot shows the draft as a card with buttons, or offers the amounts to
   choose from when one is unclear. `src/bot/layout.py: draft_card` lays it out:
   "Save it?" in bold, then the box (see step 4): the entry on one line, its
   name, date and time and amount in the same columns as an answer's list of entries
   (a long name carries on to the next line), then Spent or Income and the category.
   Cards and notices leave out the year of a day in the current year, by Jakarta's date
   (`src/ava/people/default_zone.py: default_day`), not the server's.
   **The day and time** are the ones the message writes ("tgl 16 dec", "kemarin",
   "jam 19.30"; see "Inside the rules" below), else the person's today and now
   (`drafts.py: _when`, `owners.py: owner_now`).
   **The category** comes from `src/ava/entries/categories.py: choose_category`, in
   this order: words the owner taught Yosan (`category_words`), the starter
   word lists (`parsing/keywords.py`), words 3 or more different people filed under
   the same built-in category (`src/ava/entries/shared_words.py: shared_category`, D81;
   `ava purge` rebuilds them daily with `rebuild_shared_words`), a model's guess from
   the entry's name when none of those place a spending entry (`src/ava/entries/categoriser.py`,
   its own `categorise` step, under the monthly budget, 6-second limit), then Lainnya
   (D31). Every shared word is a model call saved, so categorising gets cheaper as
   people teach Yosan.
   Every step chooses from the built-ins plus the owner's own categories (D60,
   `src/ava/entries/custom_categories.py: choices_for`), with Lainnya kept last because the
   model's guess falls back to the last choice.
   **A command with one wrong letter** (D158), "lapot" or "/lapot", is asked about:
   "Maksudmu “/lapor”? Balas “/lapor” untuk melaporkan masalah atau mengusulkan ide."
   (`src/bot/command_typos.py: ask_about_typo`). Nothing runs on the guess, and no model is
   asked. It comes last, where the text would have become a question, so an entry, a name
   waited for and a report being written all come first. A real word ("lapar") goes on as
   before (`src/ava/ask/command_slips.py: meant_command`). Only `/lapor`, while reports are
   on, and "bantuan" are guessed at here; a "/" word near neither still gets no reply.
   **A complaint about Yosan** (D158), "aplikasinya gak bisa dibuka", skips the plan reader
   in `src/bot/handlers.py: entry_from_text` and gets Ask's line pointing to `/lapor`
   ([how it's read](less-ai.md#complaints-point-to-a-report-d158)). "lapor" typed alone
   opens the report too (`src/bot/reports.py: is_report_word`). While a report waits for
   ✅ Send, a complaint gets `src/bot/report_lines.py: ReportLines.still_waiting` instead,
   which points to Send: `/lapor` would drop the waiting report (bug 257). Only "can't open
   the website" with plans on gets its plan line first, since that line names no `/lapor`.
3. **A button** (`src/bot/buttons.py`) carries typed data, one aiogram
   `CallbackData` class per kind (`src/bot/button_data.py`), matched with
   `.filter()` in `buttons_router`; old buttons in chats still read. ✅ Save confirms and saves the entry;
   the changes before it are in `src/bot/draft_edits.py`. Change amount asks for the
   right amount first; Change name asks for the new name (`on_rename`, then
   `on_new_name`, which asks again for one over 200 characters and lets a command such
   as `/help` through); Change category shows the categories; picking one of an unclear
   amount's readings is a change too. Change category (`src/bot/own_categories.py`)
   lists the built-ins, the person's own (a button carries its place in a list kept per
   draft, as a long name won't fit Telegram's 64 bytes) and ➕ Kategori baru, which takes
   the next message as a new category's name (`on_category_name`). **A change
   never saves** (`draft_edits.py: changed_draft`): it goes to `PATCH /v1/entries/drafts/{id}`,
   which keeps it in the draft's `changes` beside the reading
   (`src/ava/entries/draft_changes.py: change_draft`), and the card comes back as it now reads,
   with ✅ again. ✅ then saves the changes (`corrections.py: Corrections.over`); a category
   chosen is remembered for the owner's next entries (`confirm.py: _final_category` →
   `taught_words.py: remember_category`; a kept model guess is learned too, D123); Don't
   save drops the draft. The card then
   keeps the same box under a new heading, "✅ Saved · 14:32" or "Not saved"
   (`layout.py: saved_card`, `not_saved_card`). On the web the category is a picker on
   the draft, and ✏️ Change opens its name, amount, date and time
   (`web/src/components/add/DraftEditForm.vue`); each change comes back the same way. A
   photo sent with a
   caption is fetched from Telegram only now and attached to the new entry.
4. **A question** (anything that isn't an entry) is asked through
   `src/bot/answers.py: stream_answer`, which edits one message at most once a
   second as the words arrive. Each edit goes through
   `src/bot/formatting.py: answer_text`: the citation markers come out, and the
   model's markdown becomes Telegram formatting. It is sent as text plus
   entities, not HTML, so nothing needs escaping. The first paragraph keeps its
   bold; everything after it goes in **the box** (`src/bot/cell.py`): a
   monospace block whose every line is exactly `BLOCK_WIDTH` (55) wide, so every
   message is the same width, and wrapped text starts under its own column like
   a wrapped spreadsheet cell (a list line wraps under its text, not its `•`).
   Japanese characters take five thirds of a letter on a phone, so they are
   counted in threes and padded with Japanese-width spaces. Figures get one
   fixed template in the box (`src/bot/figures.py: laid_out`): Entry / Date /
   Amount columns, amounts on the right edge, the day short in the person's
   language ("3 Dec", "3 Des", "12/3"), with the year when it isn't this year. Yosan's
   server decides that, by the person's own day; the bot keeps each day as written
   (`formatting.py: _with_own_day`), so a day that doesn't exist can't stop an answer.
   The model never writes entry rows: it writes
   `[[entries]]`, and Yosan's server fills in the entries its searches found as
   it streams (`src/ava/ask/answer_tables.py: TableFiller`, in `ava/ask/answer.py: _generate`),
   each with its citation, so it saves the model's tokens and stays grounded.
   Totals by category come as `- Makan: Rp185.000` lines and get the same block
   without a header. A long name wraps inside its column, never cut; a markdown
   table gets the same look. While the answer is still arriving, a half-written
   citation, list line, table row or `**` is held back. An answer longer than one
   Telegram message (4,096 characters) loses the box's last lines to a note saying so
   (`src/bot/message_size.py: boxed_within_limit`), or Telegram would refuse the edit and
   the answer would stop half-shown, without its thumbs. The finished answer gets 👍
   and 👎 under it, with the quick questions below them (`answers.py: answer_buttons`, D125;
   see [Plain money questions](plain-questions.md)); a tap on a thumb (`on_rate`) sends it to
   `POST /v1/questions/{id}/feedback` (`src/ava/api/feedback.py`), which keeps it only
   for the person's own answered question in that scope
   (`src/ava/ask/answer_feedback.py: rate_answer`), and the chosen thumb gets a tick. An
   answer shown with the ⚠️ warning counts as answered here, though Ava records it as failed
   (`_was_shown`, bug 150). For an answer Ava no longer has for them (a 404) the toast says
   it can't be rated, not "try again". On the web, `components/ask/AnswerRating.vue` does
   the same under each answer through `/api/questions/{id}/feedback` (`web/src/lib/chat.ts:
   rate`), and the Ask thread brings the thumb back on reload
   (`src/ava/ask/chat_read.py: read_thread`, `ratings_for`).
5. **The check before sending** (`src/bot/cell.py: sendable`): every message
   the bot sends or edits goes through it. `box_problems` lists any box line
   that isn't exactly `BLOCK_WIDTH` wide or whose Japanese isn't padded to
   threes; a message with a problem has its box laid out again (wrapped and
   padded, each line under its own indent) before it goes, and a warning is
   logged. `tests/bot/test_message_shape.py` runs every kind of message, in all
   three languages, through the same check.
6. **Delete** (`/delete`, then a button) asks Yosan to delete the person, which
   stops everything at once; `/undo` keeps their data during the 3 days.
   It works without the newest agreement (`people.py: known_user`), since
   deleting is how consent is withdrawn (D35).
7. **An invite link** (`t.me/<bot>?start=join_<token>`, `handlers.py: _join`)
   asks to join the business behind it (`POST /v1/businesses/join`,
   `decisions.py: ask_to_join`); the person waits, and the business's owner is told (D79). A
   newcomer accepts the agreement first; the token rides along in the Accept
   button's data, so accepting still joins.
8. **The admin's notice** (`src/bot/decisions.py: tell_admin_of_newcomer`, and
   `src/web/routes/agreement.py: accept` on the web) is sent once, when a newcomer
   accepts the agreement and so first exists in Yosan, built by `src/bot/replies.py: newcomer_notice`: their name,
   @username, Telegram id and Yosan user id (D23 addendum). Never an IP or device.

## Inside the rules: from "ramen ¥1200" to an amount and a currency

The rules are pure code: no database, no model. `src/ava/parsing/message.py`
reads a whole message, `amount.py` finds the amounts in it, and a labelled
corpus (`parsing/corpus/`) checks both.

```mermaid
flowchart TD
    text[message text] --> sens["drafts.py calls sensitive.py: looks_sensitive<br/>a card or account number: refused, never stored"]
    sens --> read["message.py: read_message"]
    read --> when["when.py: take_out_when<br/>dates.py: find_date, times.py: find_time"]
    when --> find["amount.py: find_amounts<br/>one pattern finds each amount and its marks"]
    find --> digits["numbers.py: number_readings<br/>what the dots and commas mean"]
    find --> words["spelled.py: number words and slang"]
    read --> labels["money_numbers.py: amounts_that_could_be_money<br/>drops dates, counts, title numbers"]
    read --> judge["message.py: _judge_money<br/>one amount? a currency Yosan reads?"]
    judge --> result["ParsedEntry (sure) or AmbiguousEntry (ask)<br/>amount_minor + currency"]
    result --> facade["message.py: parse_message<br/>today's callers: refuses yen"]
```

1. **The sensitive check** (`parsing/sensitive.py: looks_sensitive`) runs
   first, in `src/ava/entries/drafts.py`, so a card number is refused whatever else the
   message says. Every other way a name comes in passes the same check (bug 124): a draft's
   or a saved entry's new name (`draft_changes.py: check_change`, `changes.py:
   change_entry`), the web form's name, and the name a receipt upload keeps
   (`api/receipts.py: AttachForm`).
2. **The date and time come out first** (`parsing/when.py: take_out_when`, P6): a
   day with a month's name ("16 dec", "16 desember"), digits after "tgl" ("tgl 16/12")
   or with a year ("16/12/2026"), "tgl 16" alone, or a day word: "kemarin",
   "kemarin lusa", "tadi malam", "hari ini", or 昨日, おととい and 今日 standing alone
   ("今日のおすすめ" stays a name), and 昨日 or 一昨日 glued on at the start ("昨日コーヒー"). "semalam" isn't read: it is also "one night"
   (`dates.py: find_date`, `_day_word`); and a time after "jam"/"pukul", with a colon, or with am/pm,
   pagi/siang/sore/malam saying which half of the day (`times.py: find_time`). Only
   forms that can't be money are read: a bare "1/2" or "19.30" stays in the text. The
   message has no year or month, so `SaidDate.on(today)` picks the nearest such day
   to the person's today. The entry's name then drops a leading beli, bayar or nonton
   ("nonton doomsday" is "doomsday", `message.py: name_from`); the category is still
   chosen from the whole description.
3. **Finding amounts** (`amount.py: find_amounts`): one regular expression
   finds each amount with its marks: `Rp`/`IDR`/`rupiah` before or after it, a
   yen mark (`¥`, `￥`, `yen`, `円`, `JPY`, any case, with or without a space),
   or rupiah shorthand (`rb`, `jt`, number words, slang). Each `FoundAmount`
   carries its `currency`: `JPY`, `IDR`, or `None` for plain digits. Shorthand
   with no mark is `IDR` with `is_currency_implied`, because the person never
   wrote the currency down.
4. **Reading the number** (`amount.py: _read_digits`, `_read_yen`): rupiah
   follows the Indonesian rules (`35rb`, `1,5jt`, a bare number under 1,000
   asks). A yen amount takes plain digits only, has no minimum, and stops at
   `MAX_ENTRY_YEN`; `35rb yen` asks, since `rb` is a rupiah word (D38, rule 2).
5. **Which numbers are money** (`money_numbers.py: amounts_that_could_be_money`):
   numbers that only label or count something are set aside first: after a label word
   ("tgl 25", "kamar 3", "part 2", "season 3"), before a measure ("5 kg"), an item
   count ("beli 2 kopi 50rb"), and a small number right before a last amount written
   in full ("dune part 2 86400", "iphone 15 rp12.000.000"), which belongs to the name.
   Next to shorthand ("iphone 15 10jt") the small number might be shorthand too, so
   that still asks.
6. **Judging the message** (`message.py: _judge_money`): another currency
   (`$`, `usd`, …) is refused, and so is a yen mark that sits on no amount
   ("makan¥1200"); several amounts ask.
7. **Two doors** (`message.py`): `read_message` returns the currency as read,
   and a person's own ledger uses it. `parse_message` is the rupiah-only reading
   a business ledger uses: it refuses anything about yen as a foreign currency.
8. **The home currency** (`parsing/home_currency.py: apply_home_currency`, called
   from `src/ava/entries/drafts.py: _read_for_owner`, D39): plain digits take the person's
   home currency (`users.home_currency`, read by `src/ava/request/owners.py:
   owner_home_currency`). For a person whose home is yen, `kopi 500` becomes a
   ¥500 draft to confirm, a plain number over ¥10,000,000 is refused, and
   `makan 25rb` stays rupiah with `confirm_currency` on the draft, so the bot and
   the web say how it was read. Gate G2 lets yen into a person's own ledger only.

## Rupiah and yen side by side (D39)

- **Setting it:** the first setup after approval asks it (D43, `src/bot/setup.py`,
  `SetupScreen.vue`); anyone can change it on the web's Account page
  (`POST /api/home-currency` → `PUT /v1/people/{id}/home-currency`,
  `src/ava/api/currency.py`). Only new entries follow a change.
- **Showing it:** the bot writes `¥1,200` beside `Rp35.000` (`src/bot/replies.py:
  money`), and so does the web (`web/src/lib/money.ts`). Home, Entries and
  Insights show one currency's totals at a time, picked on the Rp / ¥ switch
  (`web/src/components/ui/CurrencySwitch.vue`, `web/src/lib/currency.ts`); the two
  are never added together or converted.
- **Answering about it:** the answer model is told to keep rupiah and yen apart
  and write yen as `¥1,200` (`src/ava/ask/prompts.py`), and `graders.py:
  numbers_from_tools` checks yen figures as well as rupiah ones.
