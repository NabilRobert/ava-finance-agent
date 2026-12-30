// English, the words around the user agreement: the same keys as ../id/agreement.ts.
import type agreementId from '../id/agreement'

const agreement: typeof agreementId = {
  agreement: {
    kicker: 'Before you start',
    head: 'Terms & privacy',
    intro: 'Read this, then accept it so Yosan can keep your records. Until then, nothing is kept.',
    renewed: 'The terms have changed. Accept the new version to keep using Yosan.',
    // What each version changed, shown to someone already in Yosan who owes it.
    changes: {
      v11: 'New in version 11: Yosan is now a paid service, with the first month free. If your account existed before version 11 took effect, you can keep using Yosan without paying. Yosan now keeps the username you choose and, if you pay for a plan, the payment and its proof of transfer. Your email, if you have one, is also used for payment news and plan reminders.',
      v5: "New in version 5: the operator sees your Telegram name and {'@'}username. From now on, Yosan asks you to accept again only for big changes, and a new feature that uses data in a new way (such as reading receipts) stays off until you switch it on.",
      v4: "New in version 4: if Yosan read an entry wrong, the operator may fix it (never delete it), and you'll be told on Telegram.",
    },
    version: 'Version {version}',
    // A short reading of the agreement (board Agreement), written for its version 11 (D139).
    // Drafts and learned names (D121, D126) aren't in it. A display aid, not the agreement. The full text
    // stays one tap away and is what's agreed to. Update both together, with SUMMARY_VERSION in AgreementScreen.vue.
    summary: {
      about: {
        title: 'What Yosan is',
        note: 'It records the transactions you send on Telegram, WhatsApp or the web, and answers questions about them. The answers are written by an AI model. A paid service, open to anyone: the first month is free, then it’s paid by bank transfer and doesn’t renew by itself; the limits and the price are on the Plan page. An unpaid account is frozen after 3 extra days, then deleted after 30 days. An account that existed before version 11 took effect doesn’t have to pay.',
      },
      notAdvice: {
        title: 'What Yosan is not',
        note: 'Not financial, tax or legal advice. Yosan can be wrong, so check the figures.',
      },
      dontSend: {
        title: 'What not to send',
        note: 'Passwords, PINs, one-time codes, full card or account numbers, ID numbers (NIK or KTP), or health matters.',
      },
      kept: {
        title: 'What Yosan keeps',
        note: 'Your Telegram ID and name, or your WhatsApp ID and phone (the operator doesn’t see the number, unless you give it as your contact number for a plan); the username you choose, your time zone, transactions, encrypted receipt photos and your chat with Yosan for 90 days; a record of what Yosan did with each message, never what you wrote. An email if you sign up with one or add one, used for sign-in codes, one welcome email, payment news and plan reminders; a web sign-up that connects no chat within 7 days is deleted. If you pay for a plan: the payment and its proof of transfer, which the operator sees and which is deleted one year after it’s decided, and your contact number, so the operator can reach you if something goes wrong. Reports you send, until 90 days after they’re dealt with. A password only as a hash. Never sold or used for ads.',
      },
      others: {
        title: 'Who else handles it',
        note: 'Your questions, and the names of transactions whose category isn’t known yet, go to the AI model provider. Telegram and WhatsApp (run by Meta, reached through an unofficial gateway that WhatsApp may stop) carry your messages. Resend sends your email codes, the welcome email, payment news and plan reminders. Cloudflare Turnstile checks, with your IP address, that a person is asking for an email code. Photos and files aren’t sent unless you turn on receipt reading.',
      },
      howLong: {
        title: 'How long, and how to delete it',
        note: 'Until you delete it: /delete, "Delete my data", or HAPUS DATA on WhatsApp, with 3 days to /undo. A blocked account is deleted after 7 days; a fingerprint of its Telegram, WhatsApp, phone and email stays so it can’t sign up again. The record of an approved payment, with your username and name, is kept for 10 years, also after the account is deleted. A keyed fingerprint of your ids, phone number and email stays too, so the free month can only be used once.',
      },
    },
    readFull: 'Read the full text',
    readSummary: 'Back to the summary',
    accept: 'I agree',
    decline: "I don't agree",
    accepting: 'Saving…',
    loading: 'Opening the terms…',
    unavailable: "The terms can't be shown yet. Please try again later.",
    changed: 'The terms were just updated. Read the new version below.',
    declinedNewcomer: "That's fine. Nothing was kept. Yosan can't be used without this agreement.",
    declinedUser:
      "Yosan can't be used without this agreement, but your data stays as it is. Read it again any time, or delete your data.",
    backToSignIn: 'Back to sign-in',
    readAgain: 'Read it again',
    signOut: 'Sign out',
    termsLink: 'Terms & privacy',
    openAva: 'Open Yosan',
  },
}

export default agreement
