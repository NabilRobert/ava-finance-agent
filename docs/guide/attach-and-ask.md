# The flow inside Yosan: attaching a file and asking a question

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

```mermaid
flowchart TD
    p9["the bot, the web back end"] -- "X-Caller-Key, Idempotency-Key" --> api["src/ava/api/app.py"]
    api --> gates["src/ava/request/gates.py: admit (G1-G5)"]
    gates -- attach --> attach["src/ava/entries/attach.py: check, shrink, encrypt, store"]
    gates -- ask --> lang["src/ava/languages.py: is_answer_language"]
    lang -- "en, id or ja" --> router["src/ava/ask/router.py: route_question (D64)"]
    lang -- "another language" --> refused["refused: unsupported_language, no model"]
    router -- "advice, secrets, off topic, about Yosan" --> fixed["src/ava/ask/routes.py: fixed_line, no model"]
    router -- "holdings, agent" --> prepare["src/ava/ask/answer.py: prepare (cache, cap, load, first row)"]
    prepare -- hit --> cached["src/ava/ask/answer_cache.py: the kept answer"]
    prepare -- miss --> loop["src/ava/ask/answer.py: answer_stream (PydanticAI), in a model slot"]
    loop -- "holdings route" --> rows["src/ava/ask/routes.py: holdings_rows, then one call, no tools"]
    loop -- "agent" --> tools["src/ava/ask/tools.py: entries, holdings, help, photo ids"]
    loop --> ground["src/ava/ask/grounding.py: check_grounding"]
    attach --> rec["src/ava/request/recording.py: Recorder -> metadata writer"]
    ground --> rec
```

1. **First, the caller's key.** `create_app` puts `caller_only`
   (`src/ava/api/shared.py`) on every router it includes, so every route but
   `/health` answers 401 without `X-Caller-Key`, before any work and without
   recording anything; a route added later is covered without a line of its own
   (`tests/ava/api/test_caller_key.py` walks them all).
2. **Every request passes the gates** in `src/ava/request/gates.py: admit`: the
   caller's key again and an idempotency key (G1), the transaction's fields for an
   attach, in rupiah only (G2), a known user who isn't being deleted (G3), membership of the
   business (G4), and last the idempotency lookup (G5). The key is kept hashed
   with the person, ledger and kind of request (`gates.py: stored_key`), so two
   people sending the same key never get each other's result. The key also carries what
   it was sent for (`ava/api/shared.py: _key_for_this_request`: method, path and body), so
   only the same request sent again gets the first result. A refusal is recorded
   with its reason and returned with a matching HTTP status
   (`src/ava/api/shared.py: REFUSAL_STATUS`). Before the gates, the request's
   body is checked (`src/ava/request/fields.py`): a NUL character in a name, a name of only
   spaces, an id past Postgres's bigint, an idempotency key over 200 characters, or
   an entry's day outside 1900 to 2100 (`BoundedDay`; a message's "1/1/0001" means
   today instead) is a 422, never a database error. Once G3 and G4 pass, `check_people`
   scopes the transaction to the request's owner
   (`src/ava/database/owner_scope.py: scope_to`): from then on Postgres shows Yosan only
   that owner's rows (row-level security, migration 0021).
3. **Attach** (`src/ava/api/receipts.py: attach_file` → `src/ava/entries/attach.py: attach`)
   keeps the entry the file belongs to (`_keep_entry`): a new one counts against
   the person's entry limit, and one that exists must be the caller's own, in the
   scope they asked in, or the attach is refused as `entry_not_found` (404). While
   the files' disk has under 3 GB free, every receipt is refused as `overloaded`
   (503, `src/ava/entries/receipt_room.py: check_disk`, D68). It
   then checks the file by its content
   (`src/ava/entries/files.py: check_file`: photos up to 10 MB, PDFs up to 2 MB), turns an image upright as its EXIF says and
   shrinks it to 1600 px WebP in a worker thread (`shrink_image`, which refuses a
   photo cut off part way as `unsupported_file_type`), seals
   it with the owner's data key (`src/ava/crypto.py`), refuses it as `rate_limited` (429)
   if the owner kept over 50 MB of receipts in the last 24 hours (`check_quota`), writes
   the sealed file
   to the server's disk (`src/ava/entries/file_store.py`, `AVA_FILES_DIR`) and its row
   to Postgres, and remembers the result under the idempotency key. If the
   row doesn't commit, the file is removed again; if the disk refuses the file,
   the request is recorded as failed and the caller gets a 503. Each app refuses
   an upload whose `Content-Length` is already past the limit before reading it
   (`src/ava/limits/upload_limit.py`).
4. **Ask** (`src/ava/ask/answer.py`): `prepare` runs the gates and the person's
   question limit, then checks the question's language
   (`src/ava/languages.py: is_answer_language`, D41). Yosan answers in English,
   Indonesian and Japanese only; a question clearly in another language is
   refused as `unsupported_language` (HTTP 422) before the cache or the model,
   so it costs nothing. Short messages always pass. The question's language is
   named in the model's instructions, so a jailbreak can't switch it. A question
   too short to tell ("aset saya?") takes the person's own language
   (`src/ava/request/owners.py: question_language`), and English only when none is saved. Kana marks
   a short question as Japanese; kanji alone doesn't, since Chinese uses the same characters.
   Then the router reads the question in code (`src/ava/ask/router.py:
   route_question`, D64). First, a message from someone who wants to die or hurt themselves,
   or in despair and asking nothing about money, gets the kind line (`src/ava/ask/kind_line.py`,
   D156), recorded as an off_topic refusal with no mark. It comes before every other step on
   each chat, holdings, waits and menus included (`src/bot/kind_line_first.py`); an entry in
   the same message is still offered, with the line first. The rest is read with phrase tables in three languages
   (`ava/ask/router_phrases.py`). A question naming a user ID that isn't the asker's
   (`src/ava/ask/other_accounts.py`), or asking for advice or a prediction (the advice
   phrases, then what to buy, sell, hold or borrow, read by word roles in
   `src/ava/ask/money_choice.py`, D156), for secrets,
   about someone else's money, about something other than money (a subject asked about with
   no money signal, `src/ava/ask/off_topic.py`, D156; a word naming one of the person's own
   entries sends it on to the model, `answer.py` asking the database), or what Yosan is,
   how she works or who made her, gets its fixed line in the question's language
   (`src/ava/ask/routes.py: fixed_line`). A message that, read whole, only asks how to save
   ("gimana biar hemat") gets the saving tips, written by code from the month's category
   totals (`src/ava/ask/saving_tips.py: answer_saving_tips`, D156). That needs no model: it skips the cache,
   the cap and the line, and is answered at once, follow-up or not. A follow-up's
   other questions (any question with earlier turns, which in Telegram is most of
   them, D37) and anything the router is unsure of go on as below. Then `prepare` looks in the
   answer cache (`src/ava/ask/answer_cache.py: cache_key, find_answer`). The answer's language
   is part of the key, so changing languages never brings back an answer in the old one. A hit needs
   no model: `answer_stream` sends the kept answer at once and records a cache
   hit. On a miss, `prepare` checks the spending cap (`src/ava/limits/budget.py`) and
   asks the load shedder for a place in line (`src/ava/ask/load_shedding.py:
   LoadShedder.admit`); a question whose answer would land after the 15 s bar is
   refused as `overloaded`. It then writes the request as running. `answer_stream`
   waits for a free model slot (`Ticket.turn`), runs the model (one Agent built
   per run of Yosan, `src/ava/ask/agent.py`, capped at 6 model requests and 6
   tool calls by `ANSWER_LIMITS`) with four tools
   that are locked to the asking owner, streams the words, then checks the
   citations (`src/ava/ask/grounding.py`) and every figure against what the tools
   returned (`src/ava/ask/graders.py: answer_is_tied`, D122): an answer that isn't tied
   gets the warning in the question's language and is failed. An answer that advises on an
   investment or a loan (`src/ava/ask/money_choice.py: advises_on_money`, D156) gets the
   no-advice line under it and is failed too, as `advised`. It then writes the final
   row and the spend, and keeps a passed answer in the cache (`keep_answer`); that last part
   is in `src/ava/ask/record.py: conclude, finish_request`. A caller who leaves, while
   waiting for a slot or mid-answer, still gets their request closed as failed.
   The tools run in-process (`src/ava/ask/tools.py`) or, when
   `AVA_TOOLS_URL` is set, in Yosan's MCP server behind mcp-gateway
   (`src/ava/ask/mcp_tools.py: gateway_toolset`). There each call carries a
   fresh owner token in `_meta`, and the gateway checks Yosan's key, allows
   only the four tools, audits the call and scans the result for
   injection (config: `ops/gateway/ava-routes.example.yaml`).
   The entries tool shows at most 50 entries (`src/ava/entries/search.py:
   find_entries`), newest first; for "my biggest expenses" the model sets
   `biggest_first`, so a busy month's biggest entries are never left out.
   It ranks within each currency, since ¥30.000 is a smaller number than
   Rp100.000 but worth far more.
   For a category question ("how much on food", "biggest category") the model
   reads `category_totals_minor_units`: each category's total, biggest first,
   from the same query as Wawasan's categories (`search.py: sum_per_category`, which
   counts entries with no category under Lainnya, as the pages show them),
   or searches one `category` (bug 128). An entry's name may not say its
   category, so a name search for "makan" misses the coffees filed under Makan.
   For "sisa" or "how much is left", a search no name or category narrows also
   gives `left_over`, income less spending per currency, which the model quotes
   (`src/ava/entries/left_over.py`, D122).
   `entry_count` says how many entries the totals cover; the answer's
   "Answered from N of your entries" shows it, and the cited rows are examples
   (`tools.py: AskDeps.entries_covered`, `AnswerSources.vue`).
   The fourth tool, `holdings_worth` (slice A4), gives the person's worth on a
   day, worked out by the worth function (`src/ava/ask/holdings.py:
   holdings_for_model`), only for a personal question with assets switched on,
   and only for a day from 1900 to 2100 (`fields.py: FIRST_DAY, LAST_DAY`; the
   API's `GET .../worth?day=` refuses others with a 422).
   A holdings question the router took (one holding's worth, the holdings list,
   what is owed) doesn't use the tool: `ava/ask/answer.py: _open_stream` looks the rows up
   first with the same call (`ava/ask/routes.py: holdings_rows`), then the rows agent
   (`ava/ask/agent.py: build_rows_agent`, no tools, `ROWS_LIMITS`: one request) writes
   the answer from them, sent under the question after `holdings_worth:`. A named
   holding must be one of the person's own (`is_held`); if it isn't, or assets are
   off, the question goes to the agent instead.
   The model quotes its lines and totals and cites each holding as
   `[holding:<id>]`; `note_holdings` keeps them for the grounding check and the
   numbers grader. Holdings, the assets switch (migration 0035's triggers) and
   the newest price fetch all change the cache key. Yosan never advises
   (`src/ava/ask/advice.py`, D56): the instructions carry a fixed line in three
   languages, and the `no_advice` grader checks every answer.
5. **Every step is recorded** by `src/ava/request/recording.py: Recorder` into the
   metadata tables, which is what the pipeline ingests. Drafting and confirming
   share `src/ava/request/recorded.py: recorded_request` (gates, work and record in one
   transaction); a refusal is recorded by `recorded.py: refused`, a failure on
   Yosan's side by `recorded.py: failed`. Recorded are the four kinds of request
   Yosan measures: drafts, confirms, questions and attaches. Reads, and the
   owner's own bookkeeping (changing or deleting an entry or a receipt, dropping a
   draft, making a business), pass the same gates and get the same refusals, but
   aren't recorded: counting them would need new request kinds all through the
   pipeline. A request still `running` an hour after it began (its caller left
   before the answer started, or its stream broke) is closed as failed by the
   nightly `ava purge` (`src/ava/deletion/retention.py: close_stale_requests`).
6. **Deleting an owner** (`src/ava/deletion/owners.py`) refuses them at once and clears
   their cached answers, can be undone for 3 days, then removes files, entries,
   the cache, their key and metadata. The deleted owner's kind and id go on the
   deletion list (`src/ava/deletion/restore_list.py: export_deleted`), which is kept out
   of the backups and copied beside them, from where the Mac pulls it (D44); after a restore,
   `ava deletions-reapply` deletes them again (`reapply_deleted`).
   Whether a deletion is pending, and until when, is `GET /v1/deletions/{kind}/{id}`
   (`pending_deadline`); the web puts it on `/api/me` as `delete_after`, so Account shows
   the undo after a reload, and every other page sends the person there meanwhile
   (`web/src/App.vue: keepToAllowedPages`, `web/src/lib/deletion.ts`).
