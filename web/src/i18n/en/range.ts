// English, picking a span of time: the same keys as ../id/range.ts, checked by its type.
import type rangeId from '../id/range'

const range: typeof rangeId = {
  range: {
    open: 'Pick a span of time',
    grains: { day: 'Day', month: 'Month', year: 'Year' },
    grain: 'One bar per',
    presets: {
      thisMonth: 'This month',
      lastMonth: 'Last month',
      last3: 'Last 3 months',
      last6: 'Last 6 months',
      last12: 'Last 12 months',
      thisYear: 'This year',
      lastYear: 'Last year',
      allTime: 'All time',
    },
    calendar: 'Calendar: drag from start to end, or tap the start and then the end',
    previous: 'Previous',
    next: 'Next',
    pickEnd: 'Now tap where it ends',
    tooFine: 'More than a year: shown by month',
    done: 'Done',
  },
}

export default range
