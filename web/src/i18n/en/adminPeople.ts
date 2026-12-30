// English, the admin's people list and safety tools (D91; AdminPage.vue, ApprovedPeople.vue,
// PersonActions.vue, BlockedList.vue). {days} and {blockDays} come from Ava’s graces.
export default {
  adminPeople: {
    heading: 'People ({n})',
    filter: 'Show',
    filters: { all: 'All', active: 'Active', blocked: 'Blocked', deleting: 'Being deleted' },
    noneShown: 'Nobody here.',
    blocked: 'Blocked',
    deletedAfter: 'Data deleted after {when}',
    theyAsked: 'They asked for this themselves: only they can undo it.',
    actionsFor: 'Actions for {who}',
    actions: {
      block: 'Block',
      unblock: 'Unblock',
      delete: 'Delete data',
      sooner: 'Delete sooner',
      undo: 'Undo deletion',
      freeze: 'Freeze',
      unfreeze: 'Unfreeze',
      testUser: 'Make a test user',
      endTestUser: 'End test user status',
    },
    confirm: {
      block:
        'Block {who}? The account shuts at once and its data is deleted after {blockDays} days unless you unblock it. They aren’t told.',
      unblock: 'Unblock {who}? The account opens again and its deletion is cancelled.',
      delete:
        'Delete {who}’s data? Yosan stops using it at once and deletes it after {days} days. You can undo it before then.',
      sooner: 'Delete {who}’s data sooner? It goes after {days} days instead. Unblock still keeps it until then.',
      undo: 'Keep {who}’s data? The deletion is cancelled.',
      freeze:
        'Freeze {who}’s account, as they asked? Yosan stops recording and answering for them until you unfreeze it. Their data is kept, and they’re told.',
      unfreeze: 'Unfreeze {who}’s account? Yosan records and answers for them again, and they’re told.',
      testUser:
        'Make {who} a test user? Yosan is free for them, and their account isn’t frozen or deleted for not paying.',
      endTestUser:
        'End {who}’s test user status? After that they pay like everyone else. If their free month is over, their account can be frozen at once.',
    },
    typeToConfirm: 'Type {word} to confirm',
    frozen: 'Frozen',
    frozenSince: 'Frozen since {when}',
    unpaid: 'Not paid', // D160: their own freeze, not the one above
    unpaidSince: 'Frozen for not paying since {when}, deleted on {deleted}',
    testUser: 'Test user',
    reason: 'Reason (only you see it)',
    reasonTooLong: 'The reason can be at most {max} characters',
  },
  blockedList: {
    title: 'Blocked list',
    loading: 'Counting…',
    count:
      'No deleted blocked account is kept from signing up. | 1 deleted blocked account can’t sign up again. | {n} deleted blocked accounts can’t sign up again.',
    label: 'Telegram id, phone (with 62…), WhatsApp id or email',
    remove: 'Remove',
    note: 'Entries are fingerprints, so they can’t be listed: type the id or email to let that account sign up again.',
    removed: 'Removed: that account can sign up again.',
    noMatch: 'No entry matches that id or email.',
  },
}
