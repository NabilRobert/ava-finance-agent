// 日本語、承認後の最初の設定（D43）：../id/setup.ts と同じキー。
import type setupId from '../id/setup'

const setup: typeof setupId = {
  setup: {
    steps: { label: 'ステップ', signIn: 'ログイン', terms: '規約', username: 'ユーザー名', setup: 'Yosanの設定' },
    kicker: 'ようこそ',
    head: 'Yosan の設定',
    intro: '4つだけ選んでください。あとでアカウントページから変更できます。',
    language: '言語',
    currency: '普段使う通貨',
    currencyNote: '「kopi 500」のような記号なしの金額はこの通貨で読みます。',
    currencies: { IDR: 'ルピア (Rp)', JPY: '円 (¥)' },
    summary: '毎日のまとめ',
    summaryStates: { on: 'オン', off: 'オフ' },
    summaryTime: '時刻',
    timeZone: 'タイムゾーン',
    zones: { WIB: 'WIB', WITA: 'WITA', WIT: 'WIT', JST: 'JST' },
    save: '保存',
    saving: '保存中…',
    later: 'あとで',
    doneHead: 'ようこそ',
    doneNote: 'すべてあとでアカウントのページで変更できます。',
    summaryAt: '{state}・{time}',
    open: 'Yosan を開く',
  },
}

export default setup
