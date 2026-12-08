// Japanese, picking a span of time: the same keys as ../id/range.ts, checked by its type.
import type rangeId from '../id/range'

const range: typeof rangeId = {
  range: {
    open: '期間を選ぶ',
    grains: { day: '日', month: '月', year: '年' },
    grain: '1本あたり',
    presets: {
      thisMonth: '今月',
      lastMonth: '先月',
      last3: '過去3か月',
      last6: '過去6か月',
      last12: '過去12か月',
      thisYear: '今年',
      lastYear: '昨年',
      allTime: '全期間',
    },
    calendar: 'カレンダー：始まりから終わりまでドラッグ、または始まりと終わりをタップ',
    previous: '前へ',
    next: '次へ',
    pickEnd: '終わりの日をタップしてください',
    tooFine: '1年を超えるため月ごとに表示します',
    done: '完了',
  },
}

export default range
