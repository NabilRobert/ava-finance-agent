// Japanese, Wawasan's highlights for a span: the same keys as ../id/highlights.ts, checked by its type.
import type highlightsId from '../id/highlights'

const highlights: typeof highlightsId = {
  charts: {
    kind: 'グラフの種類',
    bars: '棒',
    line: '線',
    pace: '今月のペース',
    paceNote: '日付ごとの支出の累計',
    paceSummary: '{day}日：{amount}。{prev}の同じ日は{prevSoFar}、月全体で{prevTotal}。',
    paceAria: '支出の累計：{month}は{day}日までに{amount}、{prev}は同じ日に{prevSoFar}、月全体で{prevTotal}',
  },
  highlights: {
    compare: '比べる相手',
    compareTo: { before: '前の期間', yearAgo: '前年比' },
    vsYearAgo: '前年比',
    changeBy: '{month}比 {amount}',
    legend: { now: 'この期間', yearAgo: '1年前' },
    totalVsYearAgo: '前年比 {pct}%',
    kept: '収入の{pct}%を残せた',
    stats: {
      perDay: { spending: '1日あたりの支出', income: '1日あたりの収入' },
      days: '{n}日',
      entries: '記録',
      noCategory: 'カテゴリーなし{n}件',
      topCategory: 'いちばん大きいカテゴリー',
      biggest: { spending: 'いちばん大きい支出', income: 'いちばん大きい収入' },
    },
    biggestTitle: { spending: '大きな支出', income: '大きな収入' },
    weekday: {
      title: '曜日別',
      businessTitle: '曜日別の売上と費用',
      most: { spending: '{day}にいちばん使っている', income: '{day}にいちばん入っている' },
    },
  },
}

export default highlights
