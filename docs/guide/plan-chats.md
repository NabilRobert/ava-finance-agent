# A plan in the chats (D133, D134, D140)

WhatsApp takes the code, the photo of a proof and the word "paket", and a person can
[sign up or renew there](plan-sign-up-whatsapp.md) (D148). Telegram takes only "paket": its
bot terms allow no payment for a digital service but its own Stars. Code decides all of it:
no model reads a proof, a code or a payment message.

While plans are off (`AVA_PLANS_START_ON`), Ava answers 404 and every message is what it was
before.

## The flow on WhatsApp: from a transfer to a plan that is on

```mermaid
flowchart LR
    A[Photo of the transfer] --> B[Admin approves]
    B --> C[Chat gives the code]
    C --> D[Code sent back]
```

1. **Photo.** `whatsapp/plan_messages.py: take_as_proof` looks at every photo first, and lets
   it pass unless a request is open. The table below says what happens then. Someone with no
   Telegram is also told to send "sudah bayar" later: nothing else can tell them there (D160).
2. **Decision.** The admin approves, rejects or undoes on the web. The person hears it on
   every channel they have (D141): Telegram at once, the web's bell, and WhatsApp with their
   next reply, because Yosan never writes there first (`payments/notices.py` keeps it,
   `whatsapp/due_notices.py` says it). A code or a new proof before that reply clears it.
   Money sent back is told the same way (D146), and nothing but telling it clears that.
3. **Code.** The message to send back, "PAKET 48213", stands on its own, so it is easy to
   copy. Below it stands from when until when the plan runs without the code, so nobody
   thinks a renewal needs it.
4. **On.** `bot/plan_chat.py: reply_to_code` reads it before anything else does, so it can't
   become the name of an amount that was waiting for one.

## Which photo is the proof

Only while a request waits for payment or was rejected:

| Caption | What happens |
|---|---|
| only payment words: "sudah transfer" | kept as the proof |
| none, payment words and more ("sudah bayar listrik 200rb"), or only "lunas" or "paid", which receipts carry too | Yosan asks; "no" goes on as a receipt |
| anything else: "kopi 35rb" | a receipt, as always |

- **Already sent one?** Only a caption of payment words adds another, up to three.
- **Already approved?** The photo isn't kept, and the reply shows the code again.
- **Albums** get one answer. WhatsApp doesn't name them, so photos without
  words sent within ten seconds of a proof count as the same one (`whatsapp/plan_state.py`).
- **Files:** WhatsApp's gateway drops documents before the chat sees them, so a PDF goes
  through the web.

## Which text is a code

- The word and five digits, in any case and spacing (`ava/parsing/plan_words.py`).
- Five digits alone, only when they are the person's own waiting code. Any other number is
  still an amount.
- A code never ends in 0, so "paket 15000" is an entry. A parcel for Rp12.981 would look
  like a code; the reply then says to write "beli paket 12.981".
- Codes and payment messages are answered before the draft and the question steps, so they
  are never kept with the chat's messages.

## "paket"

The plan, its last day, what is left, and the next step: sign up, add an email first, pay,
wait, or send the code. It is read last, only where the message would have become a question
for the model, so an amount waiting for its name can still be named "paket". The bank details
are never in a chat; the reply points to the web's Paket page.

## "sudah bayar" on WhatsApp (D160)

Yosan can't write first on WhatsApp, so someone who paid asks. "sudah bayar", "udah tf" or
"lunas" gets where the payment stands (`whatsapp/paid_state.py`), read by code:

| The payment | The reply |
|---|---|
| signed up, no proof yet | send the photo |
| proof sent | still being checked |
| rejected | why, and to send a new photo |
| approved, code not used yet | the code |
| approved while the account was frozen | open again now, and which days the plan runs; no code |
| nothing open | nothing to check, and the day the plan is active until |

It only reads: it never approves, activates or postpones anything. With an amount or a thing
beside it ("sudah bayar listrik 200rb") the message is an entry.

## Frozen for not paying (D160)

1. Someone whose time ended sends "kopi 35rb". Ava's gate refuses it with
   `{"reason": "unpaid"}`, the day the account froze and the day it is deleted.
2. `bot/frozen.py: read_frozen` turns that into a `Frozen`, and `Frozen.line` writes the one
   reply for this chat and language (`bot/frozen_lines.py`): nothing was recorded, since when,
   deleted when, and what to do. WhatsApp says how to pay and download; Telegram only points to
   the web (D140).
3. Every other path that records or asks says the same line: a tapped card, a category, a
   holding, the sheet, a question. A button's alert holds 200 characters, so on Telegram the
   line comes as a message there (`alert`).
4. Once that reply was sent, `bot/told_days.py: tell_sent` tells Ava which day it named. Only a
   day that reached the person counts as a warning; a reply that failed reports nothing.
5. "paket", "sudah bayar", "perpanjang" and questions about the plan are still answered, or no
   one could pay (`whatsapp/plain_message.py: draft_or_question`, `bot/handlers.py:
   entry_from_text`). The help lines for someone in distress come before all of it (D156).

While a proof is being checked the account stays open, so "paket" says that and never that it
is frozen (`bot/plan_standing.py: is_frozen_for_not_paying`). A test user is never asked to pay.

An approval opens a frozen account at once, before its paid days begin. Then "paket", "sudah
bayar" and the notice say it is open now and which days the plan runs, and no code is asked for;
someone who asks for the code still gets it (`is_open_by_approval` in the same file).

Some questions are answered from the plan alone, before a topic's own lines
(`bot/plan_answers.py: _from_the_plan`): "kapan paketku habis" while a proof is checked or once
an approval opened the account, and "cara bayar" from a test user, who has nothing to pay
("perpanjang" too: `whatsapp/plan_sign_up.py: start`). Someone in
the free month who has paid is told the last paid day, never "free until" it: Ava gives the
free month's own last day (`free_month_ends_on`), and a later end is a paid one
(`plan_standing.py: has_paid_days`).

The reminders before the freeze and the last warning before the deletion name the same two
days (`bot/ending_lines.py`). The last warning also says that paying before that day opens
the account again; Telegram takes no payments (D140), so there it says "renew". WhatsApp's
reminders end with "kirim “perpanjang”", Telegram's with the web's Paket page.

An account paused at the person's own request (D102) keeps its own line, which names no
payment and no deletion.

## What a newcomer hears first (D160)

Once `AVA_PLANS_START_ON` is set, even to a day ahead, the first message says the first month
is free once, how long someone who used it already has to pay, and what it costs
(`bot/offer_lines.py`). WhatsApp names the price from the catalogue
(`ava/plans/catalog.py: PLANS`); Telegram links to the web's About page, which shows it.
Unset, nothing is said. Someone agreeing to a newer agreement doesn't get it.

## Telegram: "paket", and one answer for the rest

- A code, or "sudah transfer" in words or under a photo, gets one answer: pay, send the proof
  and switch the plan on at the web's Paket page (`bot/telegram_plan_lines.py:
  pay_elsewhere_text`). It names WhatsApp only when this account has one connected, as a new
  WhatsApp chat would be another account.
  Once an approval opened a frozen account, it says so and which days the plan runs.
- The photo is never fetched. A photo with any other words, or none, is what it is on any
  other day, and a file is met with silence.
- "paket" shows the plan and what is left, as on WhatsApp. The next step then names no price,
  amount or code (`bot/plan_messages.py: _next_step`).
- After Setujui, Tolak or Batalkan the web tells the person at once what happened and to open
  the Paket page. The admin's reason is there too, not in the message, as it may name an amount.

## Where to change things

- What the chats say: `bot/plan_lines.py`, in all three languages. What Telegram says about a
  payment: `bot/telegram_plan_lines.py`.
- The words that mean a payment: `ava/parsing/payment_words.py`. Which of them say it is
  done, for "sudah bayar": `whatsapp/paid_state.py: DONE_WORDS`.
- The words for the plan: `ava/parsing/plan_words.py: PLAN_WORDS`.
- The reply while frozen for not paying: `bot/frozen_lines.py`. What a newcomer hears about the
  price: `bot/offer_lines.py`.
- What "paket" shows for each state: `bot/plan_chat.py: plan_status`. The next step is
  `next_step` there for WhatsApp, and `bot/plan_messages.py: _next_step` for Telegram.
- How long WhatsApp waits for "ya" or "bukan": `whatsapp/plan_state.py: QUESTION_SECONDS`.
