// Yosan のユーザー名（D144）：ご本人が決め、必須で、本人と管理者に表示されます（v11）。
export default {
  username: {
    kicker: 'ようこそ',
    head: 'Yosan のユーザー名を選ぶ',
    intro:
      'ご自身で決めるユーザー名です。あなたと Yosan の管理者に表示され、お支払いの確認などに使います。あとで「アカウント」から変更できます。',
    label: 'Yosan のユーザー名',
    hint: '{min}〜{max}文字：英小文字・数字・ドット・アンダースコア。英字で始めます。',
    checking: '確認中…',
    free: '使えます',
    own: 'あなたのユーザー名です',
    taken: '使われています。', // the link after it offers a free one
    tooMany: '試行が多すぎます。少し待ってから、もう一度お試しください。', // the web's 30 a minute were used (bug 186)
    useSuggestion: '{suggestion} を使う',
    problems: {
      too_short: '短すぎます：{min}文字以上にしてください。',
      too_long: '長すぎます：{max}文字以内にしてください。',
      not_a_letter_first: '英字で始めてください。',
      bad_characters: '英小文字・数字・ドット・アンダースコアだけが使えます。',
      refused: 'このユーザー名は使えません。別のものをお試しください。',
    },
    save: '保存して続ける',
    saving: '保存中…',
    signOut: 'サインアウト',
  },
}
