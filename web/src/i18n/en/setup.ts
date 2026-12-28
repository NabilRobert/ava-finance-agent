// English, the first setup after approval (D43): the same keys as ../id/setup.ts.
import type setupId from '../id/setup'

const setup: typeof setupId = {
  setup: {
    steps: { label: 'Steps', signIn: 'Sign in', terms: 'Terms', username: 'Username', setup: 'Set up Yosan' },
    kicker: 'You are in',
    head: 'Set Yosan up',
    intro: 'Four quick choices. You can change any of them later on the Account page.',
    language: 'Language',
    currency: 'Currency you spend in',
    currencyNote: 'Plain amounts such as "kopi 500" are read in it.',
    currencies: { IDR: 'Rupiah (Rp)', JPY: 'Yen (¥)' },
    summary: 'Daily summary',
    summaryStates: { on: 'On', off: 'Off' },
    summaryTime: 'Time',
    timeZone: 'Time zone',
    zones: { WIB: 'WIB', WITA: 'WITA', WIT: 'WIT', JST: 'JST' },
    save: 'Save',
    saving: 'Saving…',
    later: 'Later',
    doneHead: 'Welcome',
    doneNote: 'You can change all of this later on the Account page.',
    summaryAt: '{state} · {time}',
    open: 'Open Yosan',
  },
}

export default setup
