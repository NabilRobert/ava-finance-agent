# The flow of a person's own asset kinds: from "+ Jenis baru" to a moved holding (D61)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

Beside the 12 fixed kinds, a person makes up to 20 of their own ("Saham", "Kripto"),
each for owned or owed. A holding of one is stored as kind `other` with a link
(`holdings.custom_kind_id`, migration 0036), so the worth values it by hand like
property and nothing in `worth.py` changes.

```mermaid
flowchart LR
    web["/api/assets/kinds<br/>web/routes/assets.py"] --> routes["/v1/people/{id}/holdings/kinds<br/>ava/api/holding_kinds.py"]
    bot["➕ Jenis baru<br/>bot/own_kinds.py: on_kind_name"] --> routes
    routes --> kinds["custom_holding_kinds.py<br/>add, change, delete_kind"]
    kinds --> table[(custom_holding_kinds)]
    text["saham bbca 10jt"] --> read["parsing/holdings.py: read_holding<br/>own_kinds"]
    read --> draft["ava/holdings/drafts.py: _guessed_kind"]
    draft -->|✅| holding[(holdings.custom_kind_id)]
    add["Add form, drawer"] --> choice["ava/holdings/kind_choice.py<br/>kind_in_step, check_custom_kind"]
    choice --> holding
    holding --> worth["worth_store.py: load_holdings<br/>custom_kind_name"]
```

1. **Making one.** `POST /v1/people/{id}/holdings/kinds` (`src/ava/api/holding_kinds.py:
   add`, behind the people gates and the assets switch) calls
   `src/ava/holdings/custom_holding_kinds.py: add_kind`. The name is tidied like a category's
   (`category_names.py: tidy_name`: capitalised, full-width letters made plain and hidden
   characters dropped, except the joiner inside an emoji like 👨‍👩‍👧) and refused when it's a fixed kind's in id, en or ja
   (`ava/holdings/kind_names.py: TAKEN_KIND_NAMES`; the bot and the web use the same words),
   another of theirs, or holds a card number. The look comes from `COLOURS` and `KIND_ICONS`; left out, it
   is the next colour and the tag. An owned kind also takes `is_liquid` (D95). Left out, the name decides (D108:
   `worth.py: is_liquid_kind_name`, on for a kind named for stocks or a money-market fund,
   off for any other). Account's editor shows the switch through the own-list adapter's
   `switchFor` (`web/src/lib/assetKindList.ts`), following the name until the person flips
   it, and sends no answer while untouched. An owed kind is always stored as not
   liquid, whatever is sent: a debt is never liquid. `GET` lists the fixed kinds by side,
   each owned fixed kind's liquid answer (`fixed_liquid`, D103: the person's, or Yosan's
   default), the names that start liquid (`liquid_names`, D108), theirs with a `holding_count` and `is_liquid`, and the choices.
2. **A holding of one.** The Add form and the drawer send `custom_kind_id`
   (`ava/holdings/fields.py`). `ava/holdings/kind_choice.py: kind_in_step` makes the kind `other`;
   a fixed kind sent without one clears it. `check_custom_kind` refuses another
   person's (`unknown_kind`), one of the other side (`kind_not_for_side`) or a holding
   in grams (`unit_not_for_kind`). The database's CHECK keeps `custom_kind_id` only on
   an `other`.
3. **From a message.** The holding reader takes the person's kinds as holding words
   (`parsing/holdings.py: _kind_of`): "saham bbca 10jt" is their Saham. The longest
   word wins and a tie goes to theirs. `ava/holdings/drafts.py: _guessed_kind` puts the id
   in the draft's `changes`, as if picked, and the card says its name
   (`custom_kind_name`). On Telegram the bot reads the message first, so it keeps each
   person's kind names for 5 minutes (`bot/known_kinds.py`,
   `bot/own_kinds.py: kinds_for_reading`). It asks whether assets are on first, so someone
   with them off makes no kinds call, and it keeps only Yosan's list, never a refusal, so
   their kinds read again as soon as assets are back on (bug 122). A timeout or Yosan down
   reads as no kinds, not kept, so the message still goes on as an entry.
4. **On Telegram.** 🏷️ lists the fixed kinds of the draft's side (`ava/holdings/kind_names.py:
   fixed_kinds_for`, no loan on what is owned), then theirs for that side, then
   "➕ Jenis baru" (`bot/asset_cards.py: kind_buttons`). Theirs carry an index into
   `BotContext.kind_choices`, as a uuid is too long for a button; a kind keeps its place
   there when 🏷️ is tapped again, so an older list's buttons still pick what they showed
   (`bot/own_kinds.py: _in_kept_places`). ➕ waits for the name
   (`bot/own_kinds.py: NamingKind`), makes it and picks it for the draft.
5. **Deleting one.** `DELETE .../kinds/{kind_id}?move_to=` (`custom_holding_kinds.py:
   delete_kind`) moves its open and closed holdings to an unpriced fixed kind of its
   side or another of theirs, takes it out of waiting drafts, then deletes it, in one
   transaction. It locks the drafts naming it before the kind, the order ✅ takes them
   in, so a deletion waits for a save instead of deadlocking with it.
6. **Where it shows.** The worth's lines and the drawer carry `custom_kind_id`, and
   the worth carries `custom_kinds` (`ava/api/holdings.py: _worth_answer`). Ask's lines name
   the kind by its name (`ava/ask/holdings.py: line_for_model`), and `aset.csv` has a
   `custom_kind` column (`ava/holdings/export.py`).
7. **Removed with the assets.** The D57 deletion removes them after the holdings
   (`ava/holdings/deletion.py: delete_holdings_now`); deleting the person cascades.
