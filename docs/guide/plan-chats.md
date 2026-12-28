# A plan in the chats (D133, D134)

Telegram and WhatsApp take three things about a plan: the code, the photo of a proof, and
the word "paket". Both follow the same rules, and code decides all of it: no model reads a
proof, a code or a payment message.

While plans are off (`AVA_PLANS_START_ON`), Ava answers 404 and every message is what it was
before.

## The flow: from a transfer to a plan that is on

```mermaid
flowchart LR
    A[Photo of the transfer] --> B[Admin approves]
    B --> C[Chat gives the code]
    C --> D[Code sent back]
```

1. **Photo.** `bot/plan_messages.py: take_as_proof` (WhatsApp: `whatsapp/plan_messages.py`)
   looks at every photo first, and lets it pass unless a request is open. The table below
   says what happens then.
2. **Decision.** The admin approves or rejects on the web. Someone with Telegram is told at
   once. Someone with only WhatsApp is told with their next reply, because Yosan never
   writes there first: `payments/notices.py` keeps it, `whatsapp/due_notices.py` says it.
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
- **Albums** get one answer. Telegram names the album. WhatsApp doesn't, so photos without
  words sent within ten seconds of a proof count as the same one (`whatsapp/plan_state.py`).
- **Files:** Telegram takes the bank's PDF too, while a request is open. WhatsApp's gateway
  drops documents before the chat sees them, so there a PDF goes through the web.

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

## Where to change things

- What the chats say: `bot/plan_lines.py`, for both chats and all three languages.
- The words that mean a payment: `ava/parsing/payment_words.py`.
- The words for the plan: `ava/parsing/plan_words.py: PLAN_WORDS`.
- What "paket" shows for each state: `bot/plan_chat.py: plan_status`.
- How long WhatsApp waits for "ya" or "bukan": `whatsapp/plan_state.py: QUESTION_SECONDS`.
