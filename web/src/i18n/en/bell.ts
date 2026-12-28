// English, the bell: the same keys as ../id/bell.ts, checked by its type.
import type bellId from '../id/bell'

const bell: typeof bellId = {
  bell: {
    label: 'Notifications',
    labelUnread: 'Notifications, {count} unread',
    title: 'Notifications',
    close: 'Close',
    empty: 'No notifications yet. News about your plan and payments will show up here.',
    loadFailed: "Notifications couldn't load. Try again in a moment.",
    someone: 'Someone', // a payer whose account is gone
    until: 'Until {date}', // when a maintenance announcement ends
    unread: 'Unread',
    open: 'Open',
    release: {
      title: "What's new in Yosan",
      note: 'Update of {date}: see what changed.',
    },
    kinds: {
      payment_approved: {
        title: 'Payment approved',
        note: 'Pribadi for {length} is approved. Open Plan to see the dates.',
      },
      payment_rejected: {
        title: 'Payment proof not accepted',
        note: 'Open Plan to see why and send a proof again.',
      },
      payment_undone: {
        title: 'Payment undone',
        note: 'The admin undid your payment. Open Plan for the details.',
      },
      payment_returned: {
        title: 'Your money was sent back',
        note: 'Money for Pribadi, {length}, was sent back on {returned_on}. It can take a while to show in your account.',
      },
      proof_waiting: {
        title: 'A payment proof is waiting',
        note: '{who} sent a proof for {length}. Check it in Payments.',
      },
      plan_ends_soon: {
        title: 'Pribadi ends soon',
        note: 'Your Pribadi runs until {ends_on}. Renew it in Plan to carry on.',
      },
      plan_ends_today: {
        title: 'Last day of Pribadi',
        note: 'Your Pribadi runs until {ends_on}. All your entries stay saved.',
      },
      plan_ended: {
        title: "You're on Gratis now",
        note: "From {gratis_on} you're on Gratis. All your entries stay saved.",
      },
    },
  },
}

export default bell
