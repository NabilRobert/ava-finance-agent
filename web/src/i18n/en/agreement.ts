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
      v5: "New in version 5: the operator sees your Telegram name and {'@'}username. From now on, Yosan asks you to accept again only for big changes, and a new feature that uses data in a new way (such as reading receipts) stays off until you switch it on.",
      v4: "New in version 4: if Yosan read an entry wrong, the operator may fix it (never delete it), and you'll be told on Telegram.",
    },
    version: 'Version {version}',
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
