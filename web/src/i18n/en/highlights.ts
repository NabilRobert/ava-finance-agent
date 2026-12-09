// English, Wawasan's highlights for a span: the same keys as ../id/highlights.ts, checked by its type.
import type highlightsId from '../id/highlights'

const highlights: typeof highlightsId = {
  charts: {
    kind: 'Chart type',
    bars: 'Bars',
    line: 'Line',
    pace: 'This month’s pace',
    paceNote: 'Spending added up by date',
    paceSummary: 'Day {day}: {amount}. {prev} on the same day {prevSoFar}, the whole month {prevTotal}.',
    paceAria:
      'Spending added up: {month} {amount} to day {day}, {prev} {prevSoFar} on the same day and {prevTotal} for the whole month',
  },
  highlights: {
    compare: 'Compare with',
    compareTo: { before: 'The one before', yearAgo: 'Year by year' },
    vsYearAgo: 'vs a year ago',
    changeBy: '{amount} vs {month}',
    legend: { now: 'This span', yearAgo: 'A year earlier' },
    totalVsYearAgo: '{pct}% vs a year ago',
    kept: 'Kept {pct}% of income',
    stats: {
      perDay: { spending: 'Spent per day', income: 'Earned per day' },
      days: '{n} days',
      entries: 'Entries',
      noCategory: '{n} without a category',
      topCategory: 'Biggest category',
      biggest: { spending: 'Biggest expense', income: 'Biggest income' },
    },
    biggestTitle: { spending: 'Biggest expenses', income: 'Biggest income' },
    weekday: {
      title: 'By weekday',
      businessTitle: 'Turnover & costs by weekday',
      most: { spending: 'You spend most on {day}', income: 'Most comes in on {day}' },
    },
  },
}

export default highlights
