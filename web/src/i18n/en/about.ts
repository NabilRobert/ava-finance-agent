// English, the About pages: the one inside the app (AboutPage) and the public one the
// sign-in email links to (PublicAboutPage). The same keys as ../id/about.ts, checked by its type.
import type aboutId from '../id/about'

const about: typeof aboutId = {
  about: {
    lead: 'Yosan is a money notebook you fill in by chat. Write it the way you’d tell a friend, {example}, and Yosan notes it. Ask any time, and Yosan answers from your own entries.',
    leadShort: 'A money notebook you fill in by chat. Write {example}, and Yosan notes it.',
    versionShort: 'Version 1.0 · December 2026',
    how: 'How it works',
    steps: {
      write: 'Write it, or send a receipt',
      writeNote: 'On Telegram, WhatsApp or the web, in your own words.',
      draft: 'Yosan prepares a draft',
      draftNote: 'Name, amount, category and date, ready to check.',
      save: 'You save it',
      saveNote: 'Nothing is noted until you press Save.',
    },
    promises: 'Yosan’s promises',
    promise: {
      photos: 'Photos never go to an AI',
      photosNote: 'Receipts and PDFs are kept as attachments. No model reads them.',
      sources: 'Answers from your entries, with sources',
      sourcesNote: 'Every answer shows the entries it used.',
      yours: 'Your data, in your hands',
      yoursNote: 'Delete any time: it stops being used at once and is gone within 3 days.',
    },
    madeBy: 'Made by',
    maker: 'Fullstack AI Engineer', // a job title, the same in every language
    // The public About (PublicAboutPage), which the sign-in email links to.
    public: {
      question: 'What is Yosan?', // the page's kicker and the sign-in footer's link; the sign-in email's link uses the same words
      head: 'A helper for your money records',
      intro:
        'Yosan is on Telegram, WhatsApp and the web. Tell it what you spent or earned, the way you’d tell a friend, or send a receipt. Ask any time, and Yosan answers from your own entries.',
      signIn: 'Sign in',
    },
  },
}

export default about
