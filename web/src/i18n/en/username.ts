// The Yosan username (D144): chosen by the person, required, seen by them and the admin (v11).
export default {
  username: {
    kicker: 'You are in',
    head: 'Choose your Yosan username',
    intro:
      "You choose it yourself. You and Yosan's admin see it, for example when your payment is checked. You can change it later on Account.",
    label: 'Yosan username',
    hint: '{min} to {max} characters: lower-case letters, digits, dots or underscores, starting with a letter.',
    checking: 'Checking…',
    free: 'Available',
    own: 'This is yours',
    taken: 'Taken.', // the link after it offers a free one
    tooMany: 'Too many tries. Wait a moment, then try again.', // the web's 30 a minute were used (bug 186)
    useSuggestion: 'Use {suggestion}',
    problems: {
      too_short: 'Too short: at least {min} characters.',
      too_long: 'Too long: at most {max} characters.',
      not_a_letter_first: 'Start with a letter.',
      bad_characters: 'Only lower-case letters, digits, dots and underscores.',
      refused: "This username can't be used. Try another.",
    },
    save: 'Save and continue',
    saving: 'Saving…',
    signOut: 'Sign out',
  },
}
