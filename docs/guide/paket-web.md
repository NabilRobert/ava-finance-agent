# The Paket page on the web (D135)

The Paket page is where someone sees their plan and pays for Pribadi. It appears in the
side menu, and under Lainnya on a phone, only once plans have started. Ava does all the
work: which plan someone is on, what they have used, the request and its states, and the
account to pay to. The page only shows Ava's answers and words them in id, en and ja.

## The flow: from "Daftar Pribadi" to Pribadi switched on

```mermaid
flowchart LR
    A[Sign up] --> B[Transfer and send a proof]
    B --> C[Admin approves]
    C --> D[Code or Aktifkan]
```

1. **The menu item.** `/api/me` says `"plans": true` from the day `PLANS_START_ON` names
   (WIB): `src/web/routes/account.py: me`. The page list shows Paket and lets it open only
   then: `web/src/lib/pages.ts: mayOpen` (`hasPlans`). A visit to /plan before that goes
   home.
2. **Reading the page.** `web/src/lib/planPage.ts: usePlanPage` asks for two things at
   once. `GET /api/plan` gives the plan today, what it has used and left, and every plan (Ava's `GET /v1/plan`, D129).
   `GET /api/plan/request` gives the newest request, whether the account has an email,
   whether paying is possible, and where to pay. Both pass straight through to Ava:
   `src/web/routes/plan.py`. If Ava answers 404, plans are off, and the page goes home.
3. **Which step shows.** `web/src/lib/plan.ts: planStep` picks one step from Ava's answer:
   frozen first, then the open request's state, then no email, no
   username, paying not available, else the sign-up. `PlanRequestStep.vue` shows that step and its one next
   action.
4. **Signing up.** Right under what Pribadi has and costs (`PlanOffers.vue`'s `offer` slot,
   filled by `PlanPage.vue`). A test user pays nothing, so none of this shows for them.
   `LengthPicker.vue` offers Ava's `choices` from the
   request view (1 bulan, 3 bulan, 6 bulan, 1 tahun) to tap, each with its price; 1 bulan is
   chosen first. The web
   keeps no list, price or date sum of its own, and `web/src/lib/plan.ts: lengthText` writes
   12 months as "1 tahun" everywhere, the admin's card included. Someone whose plan still
   runs (paid, or the free month) extends: `PlanSignUp.vue` says Perpanjang and asks first
   (ConfirmBox), with until when the plan runs and the days the new length would give. The
   extra days and an account frozen for not paying sign up with no question. `POST /api/plan/request` opens the request only
   after that; Ava fixes the amount. The step it opens is at the top of the page,
   far above on a phone, so `PlanPage.vue: openRequest` brings it into view, its heading in focus.
5. **Paying.** The waiting step lists the four steps and shows where to pay
   (`PayToCard.vue`): the amount in large text, the bank, the account number and the
   account name, with copy buttons. `ProofUpload.vue` takes a photo or PDF, but never sends
   it at once: `ProofCheck.vue` shows it first (the photo itself, or a PDF's name, size and a
   link to open it) and asks "Ini bukti transfer yang benar?", with Ya, kirim, Ganti file and
   Batal. Only Ya, kirim sends it to `POST /api/plan/request/proofs`; the web passes the file
   on with `src/ava_client/__init__.py: AvaClient.send_file`. The preview's object URL lives
   in `web/src/lib/filePreview.ts: useFilePreview`, freed on change, send and leaving. The
   question closes as soon as Ava has the file, before the page reads again (`planPage.ts: send`).
6. **Approved.** `PlanCodeCard.vue` puts Aktifkan first (`POST /api/plan/request/activation`,
   always with a null code). For someone whose WhatsApp is connected (`GET /api/whatsapp`'s
   `connected_at`), it then shows "PAKET 12345" with Salin, which copies the whole message,
   and WhatsApp with the message typed in (`WhatsAppCodeCard.vue`, given its own steps).
   Telegram takes no payment (D140), so there is no Telegram button. Without any of these,
   the plan starts by itself on `starts_by`. Telegram's messages name the "Aktifkan sekarang"
   button, so renaming it means telling the WhatsApp session.
   Nobody has to send the code (bug 172, D160): the approval is enough, and the step says
   Pribadi runs by itself to the new `active_until` (`PlanRequestStep.vue: carriesOn`).
   Yosan can't write first on WhatsApp. So someone whose only chat it is (`/api/me`'s
   `has_only_whatsapp`) gets a button once a proof is sent: it opens Yosan's chat with
   "sudah bayar" typed in, and the chat answers with the state of the payment
   (`PlanAskWhatsApp.vue`).
   The amount, the total and the code use `plain-figure` (`web/src/style.css`): the body
   face, bold, in every theme, since some display faces' 4 reads as another digit.
7. **Looking back.** `web/src/lib/ownPayments.ts: useOwnPayments` reads
   `GET /api/plan/payments` (newest first, 20 a page, "Muat yang lebih lama" for older) each
   time the page reads Ava again. `PaymentHistory.vue` lists them as Riwayat pembayaran; with
   none it isn't shown, and a failed load says so there with a retry, leaving the rest of the
   page. Each line (`OwnPaymentLine.vue`) has a badge (`badgeOf`: Aktif, Mulai, Berakhir,
   Menunggu dicek, Ditolak, Dikembalikan, Dibatalkan) and opens with FoldToggle into
   `OwnPaymentReceipt.vue`: the days it was signed up, paid and decided, the paid days, the
   plan, length and amount, the code, the reason, the day money was returned, and the proofs.
   The proofs are `ProofLinks.vue`, shared with the admin's Pembayaran: a photo opens in a new
   tab, a PDF downloads, and removed ones (after their year) say so. They come through
   `GET /api/plan/payments/{id}/proofs/{proof_id}` with a receipt's safe headers
   (`src/web/state.py: passed_file`); Ava checks each one is theirs. The plan card
   (`PlanStanding.vue`) gives the payment that runs today: when it began and ends, and the
   length, amount and day it was paid.

8. **The reminder pop-up.** A plan's end brings a reminder a day from 3 days before it to the
   last extra day, and one more 7 days before the deletion (D160); a plan that begins, or an
   account that opens again, brings good news. `GET /api/plan` carries the newest one not
   closed on the web yet (`reminder`). `AppShell.vue` reads it on the first page opened while
   plans are on (`web/src/lib/ownPlan.ts: loadPlanAndReminder`), after "Yang baru" if both
   wait, and `PlanReminderDialog.vue` shows it. Every warning names the day of the freeze and
   of the deletion, and the last two offer "Unduh data". "Bayar di Paket" and "Nanti saja" both close it and send
   `POST /api/plan/reminder-seen`, so it doesn't come back on any device. If that send fails it
   stays closed on the page and comes back next visit. A frozen person is never shown one.

## Frozen for not paying (D160)

After the free month or a paid plan come 3 extra days. Then the account is frozen until a
payment is approved, and 30 days later it is deleted. Ava works out both days
(`src/ava/plans/named_days.py`); the web only prints `frozen_on` and `deleted_on`. When Ava has
no day to name, `deleted_on` is null and the banner says the same without a date.

```mermaid
flowchart LR
    A[Free month or paid plan] --> B[Extra days]
    B --> C[Frozen: reads, but doesn't record]
    C --> D[Deleted]
```

- **Every page** has one banner with both days, "Bayar di Paket" and "Unduh data"
  (`UnpaidBanner.vue`, shown by `AppShell.vue`). Paket leaves it out, as its first card says
  the same.
- **Tambah and Tanya** stay in the menu and say why they are closed, with a way to the entries
  (`UnpaidClosed.vue`, `web/src/lib/pages.ts: closedWhileFrozen`). Every other page works.
- **A tab from before the freeze** learns of it from the first refusal (`unpaid`), which is
  told in words and reads the plan again (`web/src/lib/ownPlan.ts: catchUpOnUnpaid`).
- **An approved payment** takes the banner away as soon as Paket reads it.
- **A proof that waits** for the admin stops the freeze and the deletion. Ava still answers
  `unpaid` with the days, so `lib/plan.ts: planStanding` looks at `payment_waiting` first: the
  card says "Bukti diperiksa", the banner goes, and Add and Ask open. The note that the proof
  is checked shows only for `check`, never about a payment already approved (bug 276).
  Past the end, an approved payment (`start`) is a standing of its own, `approved`, in the
  teal chip: "Disetujui", the account is open. Neither it nor `proof_waiting` shows the
  frozen banner or closes pages (`lib/ownPlan.ts: unpaidDays`), and neither warns of the
  freeze (bug 287).
- **An approval that opened a frozen account** (`reason` unpaid, `payment_waiting` `start`)
  shows "open now, your paid days run from X to Y" (`plan.approved.openedNow`), and no code
  card and no "Start now": starting sooner would only cost them days
  (`components/plan/PlanRequestStep.vue: openedNow`). The bell's `plan_active_again` names the
  same two days (`first_day`, `ends_on`).
- **The freeze a person asks for** (D102) is another one, with its own words (`shell.frozen`):
  paying doesn't open it.

The price is said before anyone signs up: `/api/me`'s `offer` has it with the days, from Ava's
catalogue, once `PLANS_START_ON` is set (`src/web/routes/account.py: _sign_up_offer`).
`web/src/components/signin/SignUpPrice.vue` shows it on the sign-in choice, Create an account,
the no-account screen and the public About.

## Every state, and its way on

| State | What the page shows | The way on |
|---|---|---|
| Daftar pressed with no contact number | why the operator needs one, and WhatsApp's to use ([D153](contact-number.md)) | type it and save, which signs up (`ContactNumberCard.vue`), or go back to the prices |
| No email | why a paid plan needs one | add it right here (`PlanNeedsEmail.vue` uses Account's `EmailChange`), or home while email sign-in is off |
| Paying not available | that it isn't yet | home, or ask in the chat |
| Sign-up | the four lengths and the total; with Pribadi on, when the new months start | Daftar Pribadi, or Perpanjang after a check |
| Waiting for payment | the steps, where to pay | send a proof, or cancel |
| Proof sent | "1-2 hari kerja", and that nothing is frozen or deleted meanwhile | another proof, or cancel; "sudah bayar" on WhatsApp |
| Rejected | the admin's reason | a new proof, or cancel |
| Approved | Aktifkan, and the code for WhatsApp if it is connected | Aktifkan, or send the code on WhatsApp |
| Frozen for not paying | since when, the day of the deletion, what still works | sign up and pay, or "Unduh data" |
| Frozen at their own request (D102) | that they can look and cancel only | cancel, or home |
| A test user | that there is nothing to pay | nothing to do; the menu |
| A failed upload | what went wrong | "Kirim lagi" sends the same file again; the request is still on Ava's side |

The plan card on top (`PlanStanding.vue`) says how the plan stands: the free month (until
when, and that paying now adds after it), active, ending within the week, the extra days,
frozen for not paying, or a test user. Near an end it names the day of the freeze and of the
deletion (`web/src/lib/plan.ts: warnsOfFreeze`). Beside it, `PlanOffers.vue` shows what
Pribadi has and costs, then the refund line.

## Keeping the bank details safe

- Ava sends them only with an open, unpaid request, marked `no-store`. The web passes that
  header on (`src/web/routes/plan.py: PASSED_HEADERS`), so no browser or proxy keeps them.
- The page never puts them in a URL, a console line or saved state. The web's own settings
  have no bank values at all.
- Tests use part P's made-up sample (`tests/support/payments.py`). `ava_http` keeps
  payments off unless a test passes them, so a developer's .env can't reach a test.

## Where to change things

- The words: `web/src/i18n/{id,en,ja}/plan.ts` (the history's are under `plan.history`).
- The reminder's words: `plan.reminder` in the i18n files, one block per kind.
- A history badge: `badgeOf` in `web/src/lib/ownPayments.ts`, and its colour in
  `OwnPaymentLine.vue`.
- Which step shows: `web/src/lib/plan.ts: planStep`.
- The words of the freeze for not paying: `plan.unpaid` and `plan.standingNote.unpaid`.
- What "ending soon" means: `ENDING_SOON_DAYS` in `web/src/lib/plan.ts`.
- A refusal's words: `PLAN_REFUSALS` in `web/src/lib/planPage.ts`, and `plan.refusals` in the
  i18n files. `rate_limited` is a daily limit for proofs and sign-ups (bugs 175, 179), so
  those actions say "try again tomorrow" (`DAILY_LIMIT_WORDS`); anything else says "later".
