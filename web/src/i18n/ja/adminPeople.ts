// 日本語、管理画面の利用者一覧と安全のための操作（D91; AdminPage.vue、ApprovedPeople.vue、
// PersonActions.vue）。{days} と {blockDays} は Ava の猶予期間から。
export default {
  adminPeople: {
    heading: '利用者（{n}）',
    filter: '表示',
    filters: { all: 'すべて', active: '利用中', blocked: 'ブロック中', deleting: '削除予定' },
    noneShown: '該当する人はいません。',
    blocked: 'ブロック中',
    deletedAfter: '{when} 以降にデータを削除',
    theyAsked: '本人が依頼した削除です。取り消せるのは本人だけです。',
    actionsFor: '{who} への操作',
    actions: {
      block: 'ブロック',
      unblock: 'ブロック解除',
      delete: 'データを削除',
      sooner: '早めに削除',
      undo: '削除を取り消す',
      freeze: '凍結',
      unfreeze: '凍結を解除',
      testUser: 'Make a test user',
      endTestUser: 'End test user status',
    },
    confirm: {
      block:
        '{who} をブロックしますか？アカウントはすぐに閉じられ、ブロックを解除しない限り {blockDays} 日後にデータが削除されます。本人には知らされません。',
      unblock: '{who} のブロックを解除しますか？アカウントが再び使えるようになり、削除は取り消されます。',
      delete:
        '{who} のデータを削除しますか？Yosan はすぐに使用をやめ、{days} 日後に削除します。それまでは取り消せます。',
      sooner: '{who} のデータを早めに削除しますか？{days} 日後に削除されます。それまではブロック解除で残せます。',
      undo: '{who} のデータを残しますか？削除は取り消されます。',
      freeze:
        '本人の希望どおり {who} のアカウントを凍結しますか？解除するまで Yosan は記録も回答もしません。データは保管され、本人に知らせます。',
      unfreeze: '{who} のアカウントの凍結を解除しますか？Yosan はまた記録と回答をし、本人に知らせます。',
      testUser:
        'Make {who} a test user? Yosan is free for them, and their account isn’t frozen or deleted for not paying.',
      endTestUser:
        'End {who}’s test user status? After that they pay like everyone else. If their free month is over, their account can be frozen at once.',
    },
    typeToConfirm: '確認のため {word} と入力してください',
    frozen: '凍結中',
    frozenSince: '{when} から凍結中',
    unpaid: 'Not paid', // D160: their own freeze, not the one above
    unpaidSince: 'Frozen for not paying since {when}',
    unpaidDeletedOn: 'Frozen for not paying since {when}, deleted on {deleted}',
    testUser: 'Test user',
    reason: '理由（あなたにだけ表示）',
    reasonTooLong: '理由は {max} 文字までです',
  },
  // Said on both cards below.
  fingerprintList: {
    loading: '数えています…',
    label: 'Telegram ID、電話番号（62… から）、WhatsApp ID またはメールアドレス',
    remove: 'リストから外す',
  },
  blockedList: {
    title: 'ブロックリスト',
    count: '削除済みのブロックしたアカウント {n} 件は再登録できません。',
    note: '中身は指紋（ハッシュ）なので一覧にはできません。ID かメールアドレスを入力すると、そのアカウントは再登録できるようになります。',
    removed: '外しました。そのアカウントは再登録できます。',
    noMatch: 'その ID やメールアドレスに当たるものはありません。',
  },
  freeMonthList: {
    title: 'Free month list',
    count:
      'No identifier has used its free month. | 1 identifier has used its free month. | {n} identifiers have used their free month.',
    note: 'Entries are fingerprints, so they can’t be listed: type the id, number or email to give that person a free month again. If they have no account yet, only what you type is removed.',
    removed: 'Removed from the list.',
    until: 'Removed: their free month now runs until {date}.',
    over: 'Removed from the list, but their free month was over on {date}. If needed, make them a test user.',
    canSignUp: 'Removed: if that person signs up, they get a free month.',
    paid: 'Removed from the list. That person has already paid, so their days stay as they are.',
    noMatch: 'No entry matches that id, number or email.',
  },
}
