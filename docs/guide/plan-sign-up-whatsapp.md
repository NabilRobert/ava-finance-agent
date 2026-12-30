# Signing up for Pribadi in WhatsApp (D148)

On WhatsApp a person can sign up for Pribadi, or renew it, without opening the web first.
They open it once, to see the account to pay to: that is never in a chat. Telegram only
points to the web, because its terms allow no payment there (D140).

## The flow: "perpanjang 3 bulan"

```mermaid
flowchart LR
    A[perpanjang 3 bulan] --> B[Rp120.000, ya?]
    B --> C[ya: request made]
    C --> D[Transfer and photo]
```

1. **The words.** `ava/parsing/plan_questions.py: read_plan_question` reads the message.
   `whatsapp/plan_messages.py: reply_about_plan` sends RENEW and SIGN_UP to
   `whatsapp/plan_sign_up.py: start`. It is read last, where the message would have gone to
   the model, as "paket" is.
2. **The length.** "perpanjang" alone lists 1, 3, 6 and 12 months with their prices, and "3" or
   "3 bulan" picks one. The prices come from Ava's catalogue with every request.
3. **The price.** Only "ya" makes the request (`plan_sign_up.py: _answer_yes`), through
   `POST /v1/people/{user_id}/plan-request`, the route the web uses.
4. **The contact number,** only for someone who gave none (D153): "ya" to WhatsApp's own, or a
   number typed and then checked ([a payer's contact number](contact-number.md)).
5. **What to do next.** The reply names the amount and links to the Paket page, where the
   account is. The proof is then sent in the chat ([a plan in the chats](plan-chats.md)).

## What "ya" means

The question is for the very next message (`whatsapp/plan_state.py: SignUpMemory`).

| The next message | What happens |
|---|---|
| "ya" | the request is made; a draft that was waiting stays as it was |
| "ya" after the price changed | no request: the new price is said and asked again, or the lengths when that one is no longer sold (`_price_changed`) |
| "simpan" | saves the waiting draft, and nobody is signed up |
| "batal", "tidak" | nothing is made, and a waiting draft stays |
| another length ("6 bulan") | the price of that one |
| a length Yosan doesn't sell | the list again |
| "username citra" | the username is set, and the question stays open (`whatsapp/usernames.py`) |
| anything else, a photo too | read as on any other day, and the question is closed |
| "ya" after ten minutes | "that question has run out": no request, and no draft saved |
| a second "ya" | where the request stands |

- "3" alone is a length only as the answer to "how long?". At any other time it is an amount.
- A restart forgets the question, and "ya" then finds nothing open.
- WhatsApp's gateway sends a message again when its reply failed. That copy answers the same
  question, so it can't become an amount or drop a draft.

## What can be in the way

No email, no username, no account to pay to, or a request already open: the reply is the one
"paket" gives, before any price is named. Ava checks all of it again at "ya", with a paused
account and more than five sign-ups in a day. If Ava can't be reached, the question stays open.

## Where to change things

- What it says: `whatsapp/plan_sign_up_lines.py`. "paket" and the reminders that a plan is
  ending take their "send “perpanjang”" from there too (`sign_up_here`).
- The words it understands: `ava/parsing/plan_question_words/`.
- The word people are told to send ("perpanjang", "renew"): `RENEW_WORDS` in
  `ava/parsing/plan_words.py`.
- The lengths and prices: `ava/plans/catalog.py`.
- How long a question stays open: `whatsapp/plan_state.py: QUESTION_SECONDS`.
