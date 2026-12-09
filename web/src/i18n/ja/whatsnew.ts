// Japanese, "新着情報": the same keys as ../id/whatsnew.ts, checked by its type.
import type whatsNewId from '../id/whatsnew'

const whatsNew: typeof whatsNewId = {
  whatsNew: {
    title: '新着情報',
    open: '新着情報',
    gotIt: 'OK',
    releases: {
      '2026-12-09': {
        insights: {
          title: '分析がもっと詳しく',
          note: 'ホームのようなまとめ、すぐわかる数字、大きな支出、よく使う曜日。前の期間か前年と比べられ、グラフには前年の棒が並びます。',
        },
      },
      '2026-12-08-2': {
        ranges: {
          title: '好きな期間で分析',
          note: '日・月・年を選び、カレンダーをドラッグして日付から日付まで選べます。月をまたいでも大丈夫です。今月から全期間までのクイック選択もあります。',
        },
        terms: {
          title: '規約バージョン4',
          note: 'Yosan が記録を読み間違えたとき、運営者が修正することがあり、Telegram でお知らせします。続けるには新しいバージョンに同意してください。',
        },
      },
      '2026-12-08': {
        dates: {
          title: '日付と時刻を書けます',
          note: '「nonton 90rb tgl 16 dec jam 19.30」は12月16日19時30分の記録になります。日付や時刻がなければ、今日と今の時刻を使います。',
        },
        confirm: {
          title: '変更はまず確認',
          note: '下書きの名前、金額、日付、時刻、カテゴリーを変えてもすぐには保存されず、「保存」ボタン付きでもう一度表示されます。',
        },
        card: {
          title: '合計、支出、収入',
          note: 'ホームのカードで残り、支出だけ、収入だけを切り替えられます。「今月」は月全体になりました。',
        },
        times: {
          title: 'すべての記録に時刻',
          note: '記録に時刻が表示され、変更もできます。追加画面では時刻が今から始まり、現在時刻にするボタンもあります。',
        },
        theme: {
          title: '新しい見た目：MOT',
          note: 'アカウントでクラシックか MOT を選べます。新しいロゴと見出し付きです。',
        },
      },
    },
  },
}

export default whatsNew
