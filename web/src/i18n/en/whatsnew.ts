// English, "What's new": the same keys as ../id/whatsnew.ts, checked by its type.
import type whatsNewId from '../id/whatsnew'

const whatsNew: typeof whatsNewId = {
  whatsNew: {
    title: "What's new",
    open: "What's new",
    gotIt: 'Got it',
    releases: {
      '2026-12-31': {
        terms: {
          title: 'Terms, version 11',
          note: 'Yosan is now a paid service, with the first month free. If your account existed before version 11 took effect, you can keep using Yosan without paying. The terms explain how to pay, what happens to an unpaid account, when money is returned, the username you choose, and what is kept about your payment and for how long. Accept the new version to continue.',
        },
      },
      '2026-12-28': {
        terms: {
          title: 'Terms, version 10',
          note: "Asset drafts you don't save or drop are now deleted after 7 days, as entry drafts already were. Ones you already had on the day of this update were given 7 more days from that day. The terms also say that when you save an entry with the category Yosan guessed, what Yosan learns from its name is kept for you, like the words you teach it. There's nothing to accept again.",
        },
      },
      '2026-12-27': {
        terms: {
          title: 'Terms, version 9',
          note: "The sentence about backups is corrected: after you delete your data, encrypted backups made before then may still hold a copy for up to 7 days, and only the operator can open them. If a backup is ever restored, your data is deleted again. The terms also now say that entry drafts you don't save are deleted after 7 days, what assets keep if you switch them on, and that Yosan keeps a deleted account's random ID so its data stays deleted. There's nothing to accept again.",
        },
        assetsNotice: {
          title: 'Assets notice, version 2',
          note: 'If you ask Yosan about your assets, the question and its answer show on the admin page like the rest of your chat; the operator uses them only to fix problems. The notice now also names the note you can add. Assets you already have stay on, with nothing to accept again.',
        },
      },
      '2026-12-24': {
        terms: {
          title: 'Terms, version 8',
          note: "The terms now cover signing up on the web with an email, the welcome email, Cloudflare's check when you ask for an email code, and the reports you send. They also say how your data is protected, add rights, and say how a dispute is settled. There's nothing to accept again.",
        },
      },
      '2026-12-20': {
        terms: {
          title: 'Terms, version 7',
          note: "The terms now also cover WhatsApp, for when Yosan opens there, an email you may add to sign in to the web, and accounts blocked for abuse. If you use neither, the data kept hasn't changed, so there's nothing to accept again.",
        },
      },
      '2026-12-14': {
        terms: {
          title: 'Terms, version 6',
          note: "Yosan now answers with gpt-5.4-mini, a newer GPT model from OpenAI, through SumoPod as before. The data sent hasn't changed, so there's nothing to accept again.",
        },
      },
      '2026-12-09': {
        insights: {
          title: 'A fuller Wawasan',
          note: 'A summary like Home’s, quick stats, the biggest expenses and your busiest weekday. Compare with the span before, or year by year: the chart shows last year beside each bar.',
        },
        terms: {
          title: 'Terms, version 5',
          note: "The operator now sees your Telegram name and {'@'}username. After this, you’ll be asked to accept again only for big changes. Accept the new version to continue.",
        },
      },
      '2026-12-08-2': {
        ranges: {
          title: 'Wawasan for any span',
          note: 'Pick days, months or years, and drag across the calendar from one date to another, across months too. Quick picks run from this month to all time.',
        },
        terms: {
          title: 'Terms, version 4',
          note: 'If Yosan read an entry wrong, the operator may fix it, and you’ll be told on Telegram. Accept the new version to continue.',
        },
      },
      '2026-12-08': {
        dates: {
          title: 'Write the date and time',
          note: '“nonton 90rb tgl 16 dec jam 19.30” is noted on 16 Dec at 19:30. Without a date or time, Yosan uses today and now.',
        },
        confirm: {
          title: 'Every change is checked first',
          note: "Changing a draft's name, amount, date, time or category no longer saves it: the draft shows again with Save.",
        },
        card: {
          title: 'Total, spent or income',
          note: 'The Home card shows what’s left, only spending, or only income. “This month” now covers the whole month.',
        },
        times: {
          title: 'A time on every entry',
          note: 'Entries show their time, and you can change it. On Add, the time starts at now, with a button to use the current time.',
        },
        theme: {
          title: 'A new look: MOT',
          note: 'Pick the classic look or MOT in Account, with a new logo and headings.',
        },
      },
    },
  },
}

export default whatsNew
