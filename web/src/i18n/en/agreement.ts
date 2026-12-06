// English, the words around the user agreement: the same keys as ../id/agreement.ts.
import type agreementId from '../id/agreement'

const agreement: typeof agreementId = {
  agreement: {
    kicker: 'Before you start',
    head: 'Terms & privacy',
    intro: 'Read this, then accept it so Yosan can keep your records. Until then, nothing is kept.',
    renewed: 'The terms have changed. Accept the new version to keep using Yosan.',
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
