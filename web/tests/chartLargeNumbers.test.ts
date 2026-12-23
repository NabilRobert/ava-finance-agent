// Charts with very large totals: the line, its axis labels and today's total all stay inside
// the chart, and big figures are said short ("Rp19,9 M"), so nothing is cut off at any size.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { switchLang } from '@/i18n'
import { axisStep, textWidth } from '@/lib/chart'
import { formatCompact } from '@/lib/money'
import PaceChart from '@/components/charts/PaceChart.vue'

const WIDE = 1000 // PaceChart's viewBox width and height
const HIGH = 190
const GRID_LINES = 4

// A month's running total: a steady amount a day, with one sudden spike on `spikeDay`.
function runningMonth(days: number, perDay: number, spikeDay: number, spike: number): number[] {
  const totals: number[] = []
  let total = 0
  for (let day = 1; day <= days; day++) {
    total += perDay + (day === spikeDay ? spike : 0)
    totals.push(total)
  }
  return totals
}

function paceChart(thisMonth: number[], currency = 'IDR'): ReturnType<typeof mount> {
  const lastMonth = runningMonth(30, 400_000_000, 0, 0)
  return mount(PaceChart, { props: { thisMonth, lastMonth, daysInMonth: 31, currency, label: 'pace' } })
}

// Every x,y point the chart's lines pass through.
function pointsOf(chart: ReturnType<typeof mount>): { x: number; y: number }[] {
  const paths = chart.findAll('[data-test=pace-this] path, [data-test=pace-last] path')
  return paths.flatMap((path) =>
    ((path.attributes('d') ?? '').match(/-?[\d.]+,-?[\d.]+/g) ?? []).map((pair) => {
      const [x = 0, y = 0] = pair.split(',').map(Number)
      return { x, y }
    }),
  )
}

afterEach(() => switchLang('en')) // the other tests read English (setup.ts)

describe('the grid step', () => {
  // 20 in three steps needs 6.67 each: a step of 5 would stop the grid at 15.
  it('always reaches the highest value', () => {
    for (const highest of [20, 2_000_000, 19_901_216_000, 1_900_000_000_000, 7, 1]) {
      expect(axisStep(highest, GRID_LINES) * (GRID_LINES - 1)).toBeGreaterThanOrEqual(highest)
    }
  })
})

describe('a month of very large spending', () => {
  const spiked = runningMonth(23, 300_000_000, 15, 13_000_000_000) // Rp19.9 billion by the 23rd

  it('keeps the whole line inside the chart after a sudden spike', () => {
    for (const point of pointsOf(paceChart(spiked))) {
      expect(point.y).toBeGreaterThanOrEqual(0)
      expect(point.y).toBeLessThanOrEqual(HIGH)
      expect(point.x).toBeLessThanOrEqual(WIDE)
    }
  })

  it('says the axis in short billions', () => {
    switchLang('id')
    const labels = paceChart(spiked)
      .findAll('[data-test=pace-axis] text')
      .map((label) => label.text())
    expect(labels).toEqual(['0', '10 M', '20 M', '30 M'])
  })

  // Yen is always written in full, so its labels are the longest an axis gets.
  it('leaves room for the longest axis label', () => {
    const chart = paceChart(spiked, 'JPY')
    for (const label of chart.findAll('[data-test=pace-axis] text')) {
      expect(textWidth(label.text(), Number(label.attributes('font-size')))).toBeLessThanOrEqual(
        Number(label.attributes('x')),
      )
    }
  })

  it('turns today’s total to the left of its dot at the month’s end', () => {
    const chart = paceChart(runningMonth(31, 300_000_000, 15, 13_000_000_000))
    const total = chart.get('[data-test=pace-now]')
    expect(total.attributes('text-anchor')).toBe('end')
    expect(Number(total.attributes('x'))).toBeLessThan(WIDE)
  })

  it('keeps today’s total to the right of its dot early in the month', () => {
    const total = paceChart(spiked).get('[data-test=pace-now]')
    expect(total.attributes('text-anchor')).toBe('start')
  })
})

describe('compact money in billions and trillions', () => {
  it('says them as M and T in Indonesian', () => {
    switchLang('id')
    expect(formatCompact(1_200_000_000)).toBe('Rp1,2 M')
    expect(formatCompact(19_901_216_000)).toBe('Rp19,9 M')
    expect(formatCompact(3_000_000_000_000)).toBe('Rp3 T')
  })

  it('says them as bn and tn in English', () => {
    expect(formatCompact(1_200_000_000)).toBe('Rp1.2bn')
    expect(formatCompact(3_000_000_000_000)).toBe('Rp3tn')
  })

  it('counts them in 億 and 兆 in Japanese', () => {
    switchLang('ja')
    expect(formatCompact(19_900_000_000)).toBe('Rp199億')
    expect(formatCompact(3_000_000_000_000)).toBe('Rp3兆')
  })

  // 999,996,000 shows as 1,000.00 million once rounded, which is a billion.
  it('says an amount that rounds up to a billion in billions', () => {
    expect(formatCompact(999_996_000)).toBe('Rp1bn')
    expect(formatCompact(999_000_000)).toBe('Rp999m')
  })
})
