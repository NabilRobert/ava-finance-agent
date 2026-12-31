# Plan questions, answered by code (D147)

People ask about Yosan's plans in the chat: "brp harga paket 3 bulan", "kapan paketku
habis", "uangnya bisa balik?". Code reads every word of such a message and sends an
approved fixed answer. No model is called, and none of the person's AI questions is used.
A message with one word code doesn't know is no plan question, and goes on as before.

This covers WhatsApp, Telegram and the web's Tanya. The chats answer with the full text;
Tanya sends one line pointing to the Paket page.

## What the person sees

- **One question:** one message with the answer for their state (paid, free
  month, extra days, frozen for not paying, test user, an open request). "brp harga paket
  3 bulan" on WhatsApp names the price of 3 months. Telegram names no price, amount or code
  (D140), so it points to the web.
- **Two questions in one message** get two answers, in the order asked (R21). Three or
  more get the menu.
- **The plan named alone** ("paket yosan", "langganan yosan") gets the menu: eight
  topics. WhatsApp numbers them; the person replies "4" or "cara bayar". Telegram shows
  them as buttons.
- **Right after an answer,** within ten minutes:
  - "kalau 6 bulan?" or "yang 1 tahun?" asks again with that length (R22): the price, or
    renewing or signing up when that was the topic.
  - "terus gimana?" asks the same topic again, as things stand now.
  - "makasih" or "ok" gets one line back, with no model.
  - A number counts as a menu pick only right after the menu. At any other time it is an
    amount, so "4" never turns into an answer by accident.
- **Something else waiting comes first.** A draft, a bare amount waiting for its name, a
  proof question or a sign-up question is answered as before; the follow-up waits.

## The flow

```mermaid
flowchart LR
    A[Message] --> B[Read every word]
    B --> C[Pick the answer for the person's state]
    C --> D[Send it and remember the topic]
```

1. **The message arrives.**
   - WhatsApp: `whatsapp/plan_messages.py: reply_first` runs first. It answers a code, a
     proof question, a sign-up question, or the message right after a plan answer
     (`_reply_after_plan`). Otherwise the message is drafted as usual, and a message that
     is no entry reaches `reply_about_plan`.
   - Telegram: `bot/handlers.py: on_text` calls `bot/plan_messages.py: reply_after_plan`
     first, then drafts. No entry reaches `reply_about_plan`.
   - Tanya: `ava/ask/routes.py: answer_by_code` calls `ava/ask/plan_answer.py:
     plan_answer` before the router's tables.
2. **The reader reads it.** `ava/parsing/plan_questions.py: read_plan_message` turns
   the words into tokens with `ava/ask/plain_tokens.py: tokens_of` and the plan lexicon
   (`ava/parsing/plan_question_lexicon.py`). It gives the questions (topic, length,
   details), the menu, or None. Each word file sits in
   `ava/parsing/plan_question_words/<language>/`.
3. **The answer is picked.** `bot/plan_answers.py: answer_plan_message` asks Ava for the
   plan and the open request, then picks each question's line from
   `bot/plan_answer_texts/<language>.toml` (`bot/plan_texts.py: CaseTexts.line`). It
   fills the line's values (prices, days, page and button names) from
   `bot/plan_answer_values.py`. Prices and limits come from the catalog
   (`ava/plans/catalog.py`); page and button names come from the web's i18n files.
4. **It is sent and remembered.** `bot/plan_follow_ups.py: remember_plan_reply` keeps
   the topic in `bot/plan_memory.py: PlanMemory`. The next message is read against it by
   `read_after_plan`.
5. **It is counted, after it is sent.** Each answer adds one to `plan_question_counts`: a
   day, a topic and an outcome (answered, picked, to_model). There is no text and no
   person. The chats send it to `POST /v1/plan-questions/counted` once the reply is out
   (`bot/plan_follow_ups.py: send_counts`; on WhatsApp the webhook calls
   `whatsapp/plan_messages.py: send_plan_counts`), so a slow Ava never delays an answer.
   Tanya counts in-process (`ava/ask/plan_counts.py: count_plan_route`). A message with a plan word that no line
   answers is counted under "unread" as it goes to the model. Those are the misses worth
   reading again.

## Glossary

| Term | Meaning | Where |
|---|---|---|
| Topic | One of 30 things people ask about plans (price, renew, money back…). | `plan_question_lexicon.py: PlanTopic` |
| Case | A narrower question within a topic, with its own line ("price/not_sold"). | `plan_answer_texts/*.toml` |
| General answer | A topic's line when no case matches, followed by one pointer. | `CaseTexts`, `topics.<topic>.more` |
| Variant | A line for one state, channel or detail: `paid`, `telegram`, `with_length`. | `plan_texts.py: CaseTexts.line` |
| Menu | The eight topics shown for the plan named alone. | `[menu]` in the TOML; `bot/plan_menu.py` |
| Follow-up | A message right after an answer that only adds a length or asks again (R22). | `plan_questions.py: read_follow_up` |
| Follow-up time | Ten minutes; after that, or after any other message, the memory is gone. | `plan_memory.py: FOLLOW_UP_SECONDS` |
| Plan count | How many plan messages were answered, per day, topic and outcome. | `ava/plans/plan_question_counts.py` |

## Where to change things

- **A word or phrase people use:** add it to the topic's file in
  `ava/parsing/plan_question_words/<language>/`. Indonesian first, with slang and typos.
  A phrase with two meanings fails loading, so a mistake shows at once.
- **A follow-up word** ("nah", "what about"): `follow_ups.txt` in the same folders.
- **A word that compares two lengths** ("lebih hemat mana 3 bulan atau 12 bulan"):
  `choosing.txt` in the same folders, read only beside two lengths by
  `ava/parsing/plan_question_lengths.py: compares_lengths`.
- **An answer's wording:** the case's line in `bot/plan_answer_texts/<language>.toml`.
  Keep numbers and names as placeholders; `tests/bot/test_plan_texts.py` checks that
  every placeholder has a value and that Telegram's lines name no price.
- **A price, a limit or a number of days:** `ava/plans/catalog.py`; every answer reads
  it from there.
- **The menu's items or order:** `[menu]` in the TOML files.
- **How long a follow-up counts:** `bot/plan_memory.py: FOLLOW_UP_SECONDS`.
