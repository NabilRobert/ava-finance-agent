# The admin's Pembayaran on the web (D136)

Pembayaran is where the admin decides each payment for a plan. It sits in the admin's menu
beside Reports, and only the admin sees it. It shows while plans are off too, so the bank
details people will see can be checked before anyone can pay. Ava keeps the requests and does
every action (D132-D134); the page lists them and asks before each action.

## The flow: from a proof to Pribadi switched on

```mermaid
flowchart LR
    A[A proof waits] --> B[Admin opens it]
    B --> C[Setujui, after a check]
    C --> D[The person gets a code]
```

1. **The menu item.** `web/src/lib/pages.ts` lists `payments` for the admin only (`'admin'`
   audience), in the side menu and under Lainnya. Beside it in the side menu is the count of
   proofs that wait for Setujui or Tolak (`paymentsState.waitingProofs` in
   `web/src/lib/payments.ts`, from `GET /api/admin/payments/waiting-proofs`, D141). AppShell
   asks for it on each page change; none shows at 0, and a failed count keeps the last one.
2. **The list.** `web/src/lib/paymentsPage.ts: usePaymentsPage` asks
   `GET /api/admin/payments?view=&status=&when=&channel=&q=&before=` for one list: Menunggu
   (what needs a decision, shown first) or Semua (every request). Under Semua,
   `PaymentFilters.vue` narrows it by status (Aktif, Tidak aktif, Menunggu transfer, …), time
   (Baru mulai, Berakhir minggu ini, Berakhir bulan ini) and chat; the choices are lists in
   `web/src/lib/payments.ts`, and Ava decides what each matches. They combine with the search,
   which runs on Ava's side, by name, @username, tag or code. Reset shows once a filter is set.
   A new list, filter or search starts again at the newest, and only the latest load may fill
   the page, so a slow old answer never replaces a new one. "Muat yang lebih lama" adds the
   next page under the list. The web route (`src/web/routes/payments.py: payments`) takes
   Ava's own `PaymentFilters` model, so it accepts exactly what Ava accepts; it checks the
   admin, adds the admin key, and passes Ava's no-store on, because the answer holds the bank
   details.
3. **One request.** `PaymentCard.vue` shows who (the name and @username only where their
   agreement shows them, and always the tag), the number they gave to be reached on
   ([D153](contact-number.md)), the chat they use, the amount and months, the
   state, the dates, the reason, and the proofs (never the code: it is the person's own). An
   active request's badge follows Ava's `standing`: Aktif, Mulai {date} or Berakhir. A photo
   proof opens in a new tab. A PDF downloads. Both come through `GET /api/admin/payments/{id}/proofs/{proof_id}`
   with a receipt's safe headers, so neither can run anything.
4. **The actions.** `web/src/lib/payments.ts: actionsFor` offers only what the state allows,
   and `PaymentActions.vue` asks before each one (`ConfirmBox`), naming the amount, the person
   and the length. Batal or Escape sends nothing.
   - **Setujui** (waiting for the transfer, proof sent, or rejected): "Uangnya sudah masuk?"
     with the new last day (Ava's `ends_on_if_approved`; for someone on Gratis it's "paling
     lambat", as sending the code sooner ends sooner), and a warning when no proof was sent;
   - **Tolak** (proof sent): with the reason the person reads, at most 200 characters;
   - **Batalkan** (approved or active): takes the approval back;
   - **Dikembalikan** (once, after money may have come): money was sent back (D146). The box
     says the person will be told. It leaves the plan on, so while the plan is on the box also
     says to press Batalkan if all of the money went back.
5. **Telling the person.** After each action, `src/web/routes/payments.py: _decided` tells a
   Telegram person in their language what happened (`bot/telegram_plan_lines.py`), never the
   code or the reason (D140). An approval that opens a frozen account says it is open now and
   which days the plan runs, instead of asking them to press Start now; Ava marks the bot's
   own notice told, so it comes once (`plans/plan_starts.py: mark_opened_told`). A return says
   the day it was sent (`bot/plan_lines.py: returned_text`). Ava names nobody when there's nothing new, so a
   second Setujui tells no one twice. With a WhatsApp connected they also hear it with their
   next reply there, and the bell shows it (D141). The answer the page gets has the code
   blanked (`without_code`, bug 176): only the person sees it.
6. **After an action.** While one is sending, every button waits, so nothing is pressed twice;
   Ava does each action once anyway. The list loads again, so a request that moved to another
   list leaves this one, and the menu's count is asked for again. If the request changed meanwhile (Ava's `wrong_state`), the page says
   so and loads the list again.

## The account people see

The side column shows the bank, number and name exactly as the Paket page shows them
(`PayToCard.vue` with no amount). If the server has none, it says nobody can pay yet. The
details are set only on the server; no page can change them.

## Income

Above the bank details, Pemasukan (`IncomeCard.vue`, D143) shows this month's sum and how
many payments made it, the earlier months under it, and "Unduh CSV". The months come from
`GET /api/admin/payments/income` already summed by Ava: by the day of the approval in WIB. Only
Batalkan takes a payment out (D146). `web/src/lib/income.ts: splitIncome` only picks this
month out, as Rp0 when nothing came in yet. The CSV (`/api/admin/payments/income.csv`) has
one line per payment, a returned one with the day it went back. Both are admin only and keep
Ava's no-store, as the file holds names. Each decision reads the income again. A failed load
says so in the card with a retry and leaves the list.

## Where to change things

- The words: `web/src/i18n/{id,en,ja}/payments.ts`.
- Which actions a state offers: `actionsFor` in `web/src/lib/payments.ts`. Ava checks again
  in `src/ava/payments/decisions.py`.
- The longest reason: `MAX_REJECT_REASON_CHARS`, in `web/src/lib/payments.ts` and
  `src/web/routes/payments.py`, as Ava's own in `src/ava/content/payment_tables.py`.
