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
    still_frozen: 'Your account is frozen. If it isn’t paid, it is deleted on {deleted_on}.',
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
        title: 'Your time ends soon',
        note: 'It runs until {ends_on}. If it isn’t paid, your account is frozen from {frozen_on} and deleted on {deleted_on}.',
      },
      plan_ends_today: {
        title: 'The last day of your time',
        note: 'It runs until {ends_on}. If it isn’t paid, your account is frozen from {frozen_on} and deleted on {deleted_on}.',
      },
      plan_extra_day: {
        title: 'Your time has ended',
        note: 'It ended {ends_on}. If it isn’t paid, your account is frozen from {frozen_on} and deleted on {deleted_on}.',
      },
      plan_freezes_tomorrow: {
        title: 'Your account is frozen from {frozen_on}',
        note: 'There is no payment yet. If it still isn’t paid, the account and all its data are deleted on {deleted_on}.',
      },
      plan_deletion_soon: {
        title: 'Your account is deleted on {deleted_on}',
        note: 'Frozen since {frozen_on} because it isn’t paid for. Pay on Plan, or download your data in Account.',
      },
      plan_started: {
        title: 'Your Pribadi is active',
        note: 'It runs until {ends_on}. Happy recording!',
      },
      plan_active_again: {
        title: 'Your account is active again',
        note: 'It runs until {ends_on}. Yosan records and answers for you again.',
      },
    },
  },
}

export default bell
