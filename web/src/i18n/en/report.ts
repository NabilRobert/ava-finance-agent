// The page the code email's "Report it" link opens (D97): the owner says what happened,
// and the thanks is the same for every link, used, expired or made up, so it reveals
// nothing.
export default {
  report: {
    title: "Report a code you didn't ask for",
    textLabel: 'What happened?',
    textHint: "For example: you weren't signing in to Yosan when the code came.",
    privacy: 'Leave out card and account numbers.',
    send: 'Send report',
    sending: 'Sending…',
    paused: "Thanks: we've paused codes to this address for a day.",
    reviewNote: "Your report is #{reference}. We'll look at it and tell you what we decided in your Yosan chat.",
    gone: "This link was already used, or it has expired. If another code you didn't ask for comes, report it from that newest email.",
    off: "Reporting codes isn't open yet. If you didn't ask for a code, you can ignore the email.",
  },
}
