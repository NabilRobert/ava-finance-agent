// Net worth over time (board Aset, "Riwayat"; D54): Yosan's points at each month's end since
// the first holding, plus today, as the history line draws them, and the sentence over it
// ("Rp341,2 jt di Maret, Rp378,3 jt hari ini").
import type { WorthPoint } from './assets'
import { monthName, shortMonth } from './dates'
import { percentChange } from './highlights'
import { formatSignedPercent, type Translate } from './holdingLines'
import { formatCompact, type Currency } from './money'
import type { Lang } from './preferences'

const MOST_LABELS = 12 // more and they'd touch on a phone

export interface HistoryChart {
  periods: string[] // each point's day
  values: number[]
  labels: string[] // "Mar" … "Hari ini", thinned so they never overlap
}

export function historyChart(points: WorthPoint[], t: Translate, lang: Lang): HistoryChart {
  const every = Math.ceil(points.length / MOST_LABELS)
  const last = points.length - 1
  const labels = points.map((point, index) => {
    if (index === last) return t('assets.history.today')
    const fromEnd = last - index
    return fromEnd % every === 0 ? shortMonth(lang, point.day.slice(0, 7)) : ''
  })
  return {
    periods: points.map((point) => point.day),
    values: points.map((point) => point.net),
    labels,
  }
}

interface HistoryWords {
  first: string
  month: string
  now: string
}

function wordsOf(points: WorthPoint[], lang: Lang, home: Currency): HistoryWords | null {
  const [first] = points
  const latest = points.at(-1)
  if (!first || !latest) return null
  return {
    first: formatCompact(first.net, home),
    month: monthName(lang, first.day.slice(0, 7)),
    now: formatCompact(latest.net, home),
  }
}

// The sentence over the line: where it started and where it is today, and the change between
// as a percent when there is one to give (none from a net worth of nothing).
export function historySummary(points: WorthPoint[], t: Translate, lang: Lang, home: Currency): string {
  const words = wordsOf(points, lang, home)
  if (!words) return ''
  if (points.length < 2) return t('assets.history.onlyToday', { ...words })
  const change = percentChange(points.at(-1)?.net ?? 0, points[0]?.net ?? 0)
  if (change === null) return t('assets.history.summary', { ...words })
  return t('assets.history.summaryChange', { ...words, change: formatSignedPercent(change, lang, 0) })
}

// What a screen reader hears for the whole line.
export function historyLabel(points: WorthPoint[], t: Translate, lang: Lang, home: Currency): string {
  const words = wordsOf(points, lang, home)
  return words ? t('assets.history.label', { ...words }) : ''
}
