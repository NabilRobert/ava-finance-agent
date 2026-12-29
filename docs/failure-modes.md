# How Yosan fails, and how we know

Every way Yosan can fail gets a name in the metadata, so it can be counted,
charted and labelled, never just logged and lost. This page lists them: what
the person sees, what the metadata records, where it shows on the dashboard,
and what evidence we have. The design behind it is phase 4, section 6.

## The chain from a failure to the dashboard

1. A step fails and records an **error type** (`src/ava/metadata/vocabulary.py:
   ErrorType`) on its row in `steps`; the request ends `failed`.
2. A request stopped by a gate never runs: it ends `refused` with a **refusal
   reason** instead (`RefusalReason`), so refusals don't count as failures.
3. The pipeline copies both into the warehouse; `mart_failure_labels` gives
   each failed request the **rule baseline's label** (`transform/seeds/rule_labels.csv`).
4. The dashboard's Reliability page (`dashboard/pages/reliability.md`) shows
   which kind of request fails most, why requests are refused, whether
   retries help, and the labels.

## Failures while answering

| Failure | What the person sees | Error type → label | Evidence |
|---|---|---|---|
| Nothing matched the question | An answer saying nothing was found | `empty_retrieval` → `nothing_found` | 53 of 200 real runs had an empty search step; they were still answered |
| The answer cites an entry Yosan never retrieved | The answer is sent with a warning added, and not cached | `ungrounded` → `unsupported_answer` | 10 of 200 real runs, mostly totals; the grounding check caught each one |
| The answer advises on an investment or a loan | The answer is sent with the no-advice line under it, and not cached (D156) | `advised` → `gave_advice` | New with D156; the grader only recorded it before |
| An entry or tool result tries to give the model orders | The answer stops; nothing is done | `injection_blocked` → `blocked_input` | All planted injections in the real runs were blocked, by mcp-gateway or the model step |
| The model is too slow | "Couldn't answer just now" | `timeout` → `model_slow` | The real runs found the OpenAI client retrying on its own (12 s became 40 s); it no longer does, and a timeout is labelled as one |
| The model's service errors | "Couldn't answer just now" | `model_error` → `model_error` | `tests/ava/ask/test_ask_failures.py`; Yosan doesn't retry the model yet, so the Retries chart shows the synthetic world's |
| A tool breaks | "Couldn't answer just now" | `tool_error` → `tool_broken` | `tests/ava/ask/test_mcp_tools.py` |
| The database errors | "Couldn't answer just now" | `database_error` → `infrastructure` | — |
| The person leaves mid-answer | Nothing (they left) | `cancelled` → `caller_left` | Found in testing: such requests stayed `running` for ever; now closed as failed |

## Requests refused before any work

| Reason | When | HTTP |
|---|---|---|
| `missing_key` | No idempotency key on a write (a missing or wrong caller key is refused earlier, by `caller_only`, with a plain 401 and no row) | 401 |
| `unknown_user` | No such user, a declined one, or one being deleted | 404 |
| `awaiting_approval` | A newcomer Arthur hasn't approved (D23) | 403 |
| `agreement_needed` | A Telegram person who hasn't accepted the newest agreement that needs it (D35) | 403 |
| `not_a_member` | A business the person isn't an approved member of, or one not yet approved | 403 |
| `missing_transaction_fields` | An attach without the entry's name and amount, or in a currency its ledger doesn't keep (rupiah anywhere, yen only in a person's own) | 422 |
| `file_too_large`, `unsupported_file_type` | An upload over the limit, or not an image or PDF | 413, 415 |
| `budget_exhausted` | Today's slice of the monthly model budget is used (D65); questions are back tomorrow | 503 |
| `daily_limit` | The person asked their 30 questions today, counted in Postgres (D66); back after their local midnight | 429 |
| `overloaded` | Too many requests at once (load shedding, `src/ava/ask/load_shedding.py`) | 503 |

## Failures around Yosan

| Breaks | How we notice | What happens |
|---|---|---|
| Yosan is down | Its heartbeats stop, and the web back end's turn unhealthy; the watcher alerts the admin on Telegram | The web app says so (503); the bot can't reply yet (gap 2) |
| The bot or the web back end stops | Its heartbeats stop; the watcher alerts the admin on Telegram | — |
| An entry is confirmed twice (double tap) | — | Saved once: the draft is claimed atomically (found in testing: 5 taps made 3 entries) |
| The same request is sent twice | Idempotency key (I5) | The first result comes back |
| The ingest crashes mid-run | The run is marked failed | The bookmark didn't move; the next run redoes the window |
| Yosan's tables change shape | Schema version block check | The marts keep their last good state |
| A forged or replayed web login | Signature and age check | Refused (401) before anyone is registered |
| A cross-site request using the session cookie | No CSRF token | Refused (403) |
| The daily purge has no `AVA_MASTER_KEY` when a blocked person is due (D91) | The admin gets a Telegram alert saying how many wait and what to set | Nobody blocked is deleted unlisted; everyone else due is still deleted |
| Resend refuses a sign-in code (quota spent) | A warning in Yosan's log; the person sees the same "sent" answer as always (D92) | The code stays counted, so a known inbox reads like an unknown one (bug 80); they can ask again later or use Telegram. Account's add-email takes the code back and says "try later" (503 `sending_paused`) |
| Someone resets or changes a password they shouldn't | The "password changed" notice with "Not me": on Telegram at once, on WhatsApp with the next reply (D92) | A reset needs the inbox's code; "Not me" signs out everywhere and removes the password, and the owner sets a new one with a code |
| The browser's check refuses an address the server would take | The person can't send a code; no server log, since nothing is sent (D93) | The schema is never stricter than the server: its own loose address shape (not zod's patterns, bug 84), and the tests keep the server's accepted addresses. Change a limit in `web/src/lib/signinSchemas.ts` and the server together |
| Someone probes which emails have an account | Nothing to notice: every address gets the same answer, in the same time, with the same limit (D92) | An inbox on no account is sent nothing and costs no quota; a guessed code creates nobody |
| Web sign-up switched on by mistake on one side only | Nothing: email still opens no account (D94) | Ava's sign-up route answers 404 while its `WEB_SIGNUP_ON` is off, and the web refuses a newcomer by email (410) while its own is off |
| Reports switched on by mistake on one side only | Nothing is kept unseen: no form shows, or the form is refused (D98) | Ava's report routes answer 404 while its `REPORTS_ON` is off, and the web's answer 404 while the web's own is off; the bot and WhatsApp only offer `lapor` while theirs is on |
| A web sign-up never connects a chat | The account waits on Connect Telegram (D94) | The daily purge deletes it 7 days after sign-up (`unconnected_accounts` in its result); with WhatsApp it is kept (bug 66) |
| A blocked person's Telegram tries to connect to a new email account | Silence from the bot, as for anyone blocked (D91, D94) | Claim and confirm answer 403; the account stays pending and goes with the 7-day clean-up |
| A blocked person, purged, signs up by web with the same email, or adds it to a new account | Nothing opens or is added: accepting, or typing the add-email code, answers like a used code, while asking for a code answers as for anyone (bug 86) | The purge fingerprints the email's key; `/v1/email-signups` and `account_email.py: add_email` check `is_blocked_email`; the admin can remove it by typing the email |
| A newcomer-by-email cookie is copied before accepting | Nothing new: replayed after "sign out everywhere", it reads as a used code and the page asks for a new code (bug 85) | Ava signs a proof only into an account opened since it and not signed out everywhere since (`email_signup.py: _is_fresh_since`) |
| Forgot password for an inbox on no account, with web sign-up on | A code arrives (every address gets one), then "used or expired" | Nothing is created; signing in with the code instead starts the sign-up |
| An Unblock or /undo lands while the purge runs | The purge re-checks each deletion under a lock (D91, bug 75) | The person is kept; an Unblock after the lock waits, then finds them gone (404) |

## Known gaps

1. **A photo waiting for its ✅ is lost if the bot restarts:** it's held in
   the bot's memory. Unconfirmed drafts also never expire.
2. **The bot has no reply for "Yosan is down"**; the web app does. The admin
   hears about it either way: Yosan, the bot and the web back end send
   heartbeats, and the watcher alerts on Telegram when one goes quiet. That
   needs the traces viewer's address in the server's `.env`
   (`OTEL_EXPORTER_OTLP_ENDPOINT`, `AVA_TRACES_QUERY_URL`).
3. **Approvals aren't counted in the metadata yet** (D23 says they will be).
4. **The classifier isn't scored yet.** It must beat the rule baseline on the
   labelled set (P8) before its labels replace the rules on the dashboard;
   the score needs Arthur's labels.
5. **Real sign-in and the real bot are untested.** Both need the bot token,
   and sign-in needs the domain set with @BotFather and HTTPS (docs/deploy.md).

Closed: the lake used to keep deleted people's rows until a rewrite existed.
The nightly rewrite now drops them, and `tests/ava/deletion/test_end_to_end_deletion.py`
checks the lake along with every other copy.
