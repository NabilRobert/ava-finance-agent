"""The fixed answers to plan questions (D147), one TOML file per language: id.toml, en.toml,
ja.toml. All three have the same tables and keys; only the words differ.

Each file holds:

- `[format]`: `list_comma`, `list_or` and `range`, the marks the code joins {lengths} and
  {check_days} with ("1, 3, 6 atau 12", "1-2"), so no list or range is typed in a line.
- `[names]`: the web's page and button names the lines refer to ({paket_page},
  {cancel_button}…). The chats can't read the web's TypeScript, so each value is copied here,
  and its comment names the web i18n key it must equal (a test checks they match).
- `[menu]`: `intro`, `outro` and eight `[[menu.items]]`, each a `topic` and its `label`, in
  the order they are offered. A pick gives that topic's general answer.
- `[chat]`: `thanks`, the one line for "thanks" or "ok" after a plan answer.
- One table per topic, named by its PlanTopic value: `general` names the case whose line is
  the topic's general answer, and `more` is the pointer sent after it ("" when the topic has
  one case and nothing to point to).
- One table per case, `<topic>.cases.<detail>`, the detail as PlanQuestion.detail gives it.
  `text` is the line for every state and chat unless a variant fits; every case has one.

A case's variants, picked most specific first: `telegram_<state>`, `telegram` (on Telegram,
which names no price, amount or code, D140), `<state>`, then `text`. The states are paid,
free_month, grace, unpaid (frozen for not paying, D160), test_user, waiting_payment, proof_sent,
rejected and approved.

Some cases also have a named sub-variant that the code asks for when its condition holds:
`with_length` (price/per_length, WhatsApp, a sold length was said), `no_contact` (the
operator has no contact, so the line says to send {report}), `undone` (rejected/undone, the
newest approval was taken back) and `not_open` (web_access/not_open, paying isn't open yet).
On Telegram a case's Telegram lines come before these, so with_length's price never reaches
it. There is no line for an account frozen at the person's request: the chats answer them with
the freeze line before any plan answer (D102).

Lines hold placeholders in braces, filled by the code: every number, price, date, limit and
page name comes from the catalog, the settings, the person's plan or `[names]`, never typed
here. No line ever holds bank details. Each line stays under 300 characters with its
placeholders filled long, except about/compare, sign_up/steps, the limits lines and
delete_account.
"""
