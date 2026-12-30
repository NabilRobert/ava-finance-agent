# A payer's contact number (D153)

Someone who signs up for a paid plan gives a WhatsApp or phone number, so the operator can reach
them when something goes wrong with their payment, plan or account. Agreement v11 promises what
it is for; nothing else uses it.

## The flow

```mermaid
flowchart LR
    A[Person gives a number] --> B[Ava keeps one form]
    B --> C[Sign-up goes on]
    C --> D[Admin's Pembayaran shows it]
```

1. **It is asked for once someone signs up, before the request is made.** Someone looking at
   Paket sees the lengths and prices, and no box. Pressing Daftar opens
   `web/src/components/plan/ContactNumberCard.vue` where Daftar was
   (`web/src/pages/PlanPage.vue: signUp`). Saving goes on with the length they pressed
   (`goOn`), and "Kembali ke pilihan harga" gives nothing. On WhatsApp the question comes after "ya" to the price (`src/whatsapp/plan_number_step.py`). Telegram asks
   for nothing (D140): it points to the Paket page.
2. **WhatsApp's number is only offered.** `src/ava/payments/contact_number.py:
   contact_number_of` returns it as a suggestion. It is kept when the person saves it on the
   page, or says "ya" to it in the chat. A number typed in the chat is also shown back first.
3. **Ava reads it into one form** (`src/ava/people/phone_numbers.py: read_number`): E.164, "+"
   and the digits. "0812-…", "62 812…" and "+62 812…" are the same number. A foreign number
   needs its country code. Only the shape is checked: no code is sent, so they are asked to
   look at it again.
4. **The sign-up needs one.** `src/ava/payments/requests.py: sign_up` refuses with
   `needs_contact_number` until there is one, whichever way the request came.
5. **The admin sees it** under the payer's name
   (`web/src/components/payments/PayerContact.vue`), with a link that opens the admin's own
   WhatsApp, and copy. Yosan sends nothing.

## The rules

- **Changed at any time, on Paket.** Removed only when no request is open, no paid day is left
  and the grace after them is over (`remove_number`). Someone who never paid may remove theirs
  in the 3 extra days after the free month too. It takes the same turn as a sign-up, so the two
  at once can't leave a request without a number.
- **Someone frozen** can still change or remove the number they gave: v11 promises both, and
  Paket shows both buttons. A first number is new data, which a Freeze refuses, so Paket shows
  them no box (`src/ava/api/contact_number.py`).
- **Someone who signed up before it was asked** has none. Their request or plan goes on; Paket
  shows the box beside it (`web/src/lib/plan.ts: showsContactNumber`), and the admin's card
  says "Belum ada nomor". Renewing asks for one.
- **While WhatsApp asks for it, a message of digits is always a number:** never an amount, a
  menu pick or an entry. In a sentence it has to start with 0 or + and be the only digits, so
  "pulsa 0812… 50rb" is still an entry. "bukan" asks for another number; "batal" ends it, and
  nothing is made or kept.
- **Where it is not:** no log line, no chat but the person's own, no bell notice, no search, no
  payment record that outlives the account (D145), and not for signing in.
- **Kept until** they remove it or the account goes: the row in `contact_numbers` goes with its
  person. After a Block it stays until that deletion, as the username does. It is in the
  person's own download (`akun.csv`).

## Where to change things

- What counts as a number, and the lengths allowed: `src/ava/people/phone_numbers.py`.
- The words: `web/src/i18n/*/plan.ts` (`contactNumber`), `web/src/i18n/*/payments.ts`
  (`contact`) and `src/whatsapp/plan_sign_up_lines.py`.
- When it may be removed: `src/ava/payments/contact_number.py: _is_paying`.
