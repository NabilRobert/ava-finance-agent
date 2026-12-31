# The flow of assets on Telegram: from "emas 10 gram" to deleting them (slice A2)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

Slice A2 puts assets on Telegram: switching them on under a notice, writing holdings
as messages, `/aset`'s total, deleting them in five steps, and the export. `/aset`
stays silent until the bot's `BOT_ASSETS_OPEN` is set (off by default); the web's Assets
page is open. WhatsApp does the same with typed words ([its flow](assets-whatsapp.md)).

```mermaid
flowchart LR
    aset["/aset<br/>bot/assets_switch.py: on_aset"] -->|off| notice["the notice and switch<br/>ava/api/assets.py"]
    aset -->|on| worth["GET /v1/people/{id}/worth<br/>worth_store.py: worth_for"]
    text["emas 10 gram"] --> offer["bot/assets.py: offer_holding<br/>parsing/holdings.py: read_holding"]
    offer --> draft["POST /v1/holdings/drafts<br/>ava/holdings/drafts.py"]
    draft -->|✅| confirm["ava/holdings/confirm.py: confirm_holding_draft"]
    confirm --> tables[(holdings + holding_amounts)]
    aset -->|switch off| steps["bot/holding_deletion.py<br/>five steps"]
    steps --> asked[(holding_deletions)]
    asked --> job["ava purge-deletions<br/>holding_deletion.py: purge_due_holdings"]
    job --> list["deletion list: holdings line"]
```

1. **Switching on.** `/aset` with assets off shows the notice
   (`src/ava/notices/texts/assets/`) and a switch that carries its version
   (`bot/asset_cards.py: switch_buttons`, sent by `bot/assets_switch.py: show_notice`). `POST /v1/people/{id}/assets` refuses a
   stale version (409) and records the choice in `feature_choices`
   (`src/ava/api/assets.py`).
2. **A holding message.** `bot/handlers.py: on_text` asks `bot/assets.py:
   offer_holding` first. It reads the message by rules
   (`src/ava/parsing/holdings.py: read_holding`, words in `holding_words.py`), so
   "emas 10 gram" is gold, 10 g. Only for someone with assets on does it become a draft at once
   (`POST /v1/holdings/drafts`, `src/ava/holdings/drafts.py: draft_holding`); anything
   else goes on as an entry or a question. "beli emas 2jt" asks first: spending, or
   something you own? So does "tabungan bca 15jt" with assets off; "own" shows the notice,
   and switching on goes on with the message (`bot/assets.py: on_switch_for`, D119). A photo captioned with a holding is a holding too, and its photo
   isn't kept; "aset" typed alone is `/aset` (D119).
   A card holds one holding: "tabungan bca 5jt, dana darurat 10jt" drafts the first, and a
   second message names the other as it can be sent on its own
   (`src/ava/parsing/several_holdings.py: separate_holdings`,
   `bot/holding_answers.py: left_out_text`). WhatsApp says the same below its card. So is
   an entry after a holding: "tabungan bca 5jt, kopi 25rb" names "kopi 25rb". Only one with
   a category Yosan knows counts, as "emas 10 gram, beli 14jt" is about the gold.
3. **The card.** The draft shows as a card (`bot/asset_cards.py: holding_card`) with
   ✅, 🏷️ for the kind, ❌, and ✏️ Keterangan for a description. ✏️ waits for the next
   message (`bot/holding_description.py`), as "➕ Jenis baru" does, and the card comes
   back with the description under the box; a card or account number in it gets the
   same answer as in a name, and the bot keeps waiting. Tapping any button ends either
   wait, as it ends the spending card's ✏️ and ➕ waits (`bot/typed_waits.py`), so a
   later message is an entry again; a command runs and the wait stays.
   A name matching one holding
   updates it; several ask which. ✅ refuses an update counted in another unit than its
   holding (`unit_not_for_holding`): "aset antam 3jt" is rupiah, not grams of gold. A kind picked with 🏷️ that the unit no longer fits
   (gold on "tabungan 5jt", Lainnya on "emas 10 gram") takes the kind's own unit and
   drops the amount, so the card asks for it again (`ava/holdings/changes.py: refit_unit`,
   using `asset_units.py: unit_fits`). ✅ calls `src/ava/holdings/confirm.py:
   confirm_holding_draft`, which adds an amount dated the day of the ✅ (a draft
   confirmed after midnight isn't back-dated, AS13) and never rewrites one, and keeps
   a description set on the card.
4. **The total.** `/aset` with assets on reads `GET /v1/people/{id}/worth`, the worth
   function on the person's own today, and shows each line, the totals and the
   goldprice.dev credit (`bot/asset_cards.py: worth_message`). Telegram takes 4,096
   characters a message, so with many holdings the last lines are left out and counted,
   pointing to the web (`src/bot/message_size.py: most_that_fit`).
5. **Switching off and deleting (D57).** The total carries "Switch assets off", which
   asks: keep the holdings, or delete them? Keeping switches off at once. Deleting
   takes five steps (`src/bot/holding_deletion.py`): an explanation with the person's
   own numbers and the export to keep a copy, a warning with "Keep my holdings" first,
   the typed word (HAPUS, DELETE or 削除), then the date with Undo (`/undo`
   works too). Asking switches assets off and starts a 3-day grace
   (`POST /v1/people/{id}/holdings/deletion`,
   `src/ava/holdings/deletion.py: request_deletion`).
6. **The reminder and the deletion.** A loop beside polling
   (`bot/holding_deletion.py: run_holding_reminders`) sends a reminder with Undo the day
   before. After the grace the daily `ava purge-deletions` deletes the holdings, their
   amounts and drafts, but not the person, within the same cap of 2 a day as deleting
   people, and alerts the admin naming no one (`purge_due_holdings`).
7. **After a restore.** The deletion list gains `holdings:<id>:<when>`
   (`src/ava/deletion/restore_list.py: export_deleted`), and `ava deletions-reapply` removes
   holdings made before that time; its look without `--yes` exits 1 if any came back,
   which the restore drill relies on.
8. **The export.** A person's ZIP gains `aset.csv`, `aset-riwayat.csv` and `aset-likuid.csv`
   (`src/ava/holdings/export.py: holdings_files`):
   - `aset.csv` has each holding's description, its own liquid answer (`liquid_chosen`,
     blank when it follows its kind) and what it counts as (`is_liquid`, from
     `worth.py: is_liquid`). Both are blank for an owed holding, which is never liquid.
   - `aset-riwayat.csv` has each dated amount, valued with its own day's price and where
     that price came from.
   - `aset-likuid.csv` (D103) lists each owned fixed kind with the person's answer and
     `is_default` (whether it is Yosan's `LIQUID_KINDS` answer), then their own owned kinds
     A to Z with their switch. Loans and owed own kinds have no switch, so they aren't listed.
   Someone with no holdings gets none of the three.
