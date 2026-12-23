// Charts with very large totals: the line, its axis labels and today's total all stay inside
// the chart, and big figures are said short ("Rp19,9 M"), so nothing is cut off at any size,
// nor when last month had more days than this one; and no two day labels run into each other.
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

function paceChart(
  thisMonth: number[],
  currency = 'IDR',
  lastMonth = runningMonth(30, 400_000_000, 0, 0),
  daysInMonth = 31,
): ReturnType<typeof mount> {
  return mount(PaceChart, { props: { thisMonth, lastMonth, daysInMonth, currency, label: 'pace' } })
}

// A total label's box: its right end (both totals are right-aligned at the month's end), its
// width by textWidth, and its baseline.
function totalBox(chart: ReturnType<typeof mount>, testId: string): { left: number; right: number; y: number } {
  const label = chart.get(`[data-test=${testId}]`)
  const right = Number(label.attributes('x'))
  return {
    left: right - textWidth(label.text(), Number(label.attributes('font-size'))),
    right,
    y: Number(label.attributes('y')),
  }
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

describe('a label’s width', () => {
  // In Plus Jakarta Sans a 0 is 0.73 of the font size; 万 and 億 are a full em.
  it('allows for wide digits and full-width characters', () => {
    expect(textWidth('0', 10)).toBeGreaterThanOrEqual(7.3)
    expect(textWidth('万', 10)).toBeGreaterThanOrEqual(10)
  })
})

// Last month's line as drawn: every point of its path, first day first.
function lastMonthPoints(chart: ReturnType<typeof mount>): { x: number; y: number }[] {
  const path = chart.get('[data-test=pace-last] path').attributes('d') ?? ''
  return (path.match(/-?[\d.]+,-?[\d.]+/g) ?? []).map((pair) => {
    const [x = 0, y = 0] = pair.split(',').map(Number)
    return { x, y }
  })
}

describe('a shorter month after a longer one', () => {
  const march = runningMonth(31, 100_000, 0, 0)
  const tenDays = runningMonth(10, 120_000, 0, 0)

  // February after March: drawn over February's 28 or 29 days, March's last days ran past the edge.
  it.each([28, 29])('keeps all of last month inside a %i-day month', (daysInMonth) => {
    const points = lastMonthPoints(paceChart(tenDays, 'IDR', march, daysInMonth))
    expect(points).toHaveLength(31)
    for (const point of points) expect(point.x).toBeLessThanOrEqual(WIDE)
  })

  it('puts a day at the same place on both lines', () => {
    const chart = paceChart(tenDays, 'IDR', march, 28)
    const todayDot = Number(chart.get('[data-test=pace-this] circle').attributes('cx'))
    expect(lastMonthPoints(chart)[9]?.x).toBeCloseTo(todayDot, 0)
  })
})

// The day labels under the chart: each one's number, middle and width as drawn.
function dayLabels(chart: ReturnType<typeof mount>): { day: number; middle: number; width: number }[] {
  return chart.findAll('[data-test=pace-day]').map((label) => ({
    day: Number(label.text()),
    middle: Number(label.attributes('x')),
    width: textWidth(label.text(), Number(label.attributes('font-size'))),
  }))
}

describe('the day labels', () => {
  const phoneChart = (today: number, daysInMonth: number, lastMonthDays: number): ReturnType<typeof mount> =>
    mount(PaceChart, {
      props: {
        thisMonth: runningMonth(today, 100_000, 0, 0),
        lastMonth: runningMonth(lastMonthDays, 100_000, 0, 0),
        daysInMonth,
        currency: 'IDR',
        label: 'pace',
        compact: true,
      },
    })

  // On a phone a day is about 10 wide: the 9th's label once ran into the 10th's.
  it.each([
    [9, 31, 30],
    [11, 31, 30],
    [19, 31, 30],
    [21, 31, 30],
    [29, 31, 30],
    [31, 31, 30],
    [29, 29, 31], // a leap February after March: the 29th beside "30"
  ])('never touch each other on a phone on day %i of %i', (today, daysInMonth, lastMonthDays) => {
    const labels = dayLabels(phoneChart(today, daysInMonth, lastMonthDays))
    expect(labels.map((label) => label.day)).toContain(today)
    labels.slice(1).forEach((label, index) => {
      const before = labels[index] ?? label
      expect(label.middle - before.middle).toBeGreaterThanOrEqual((label.width + before.width) / 2)
    })
  })

  // A day is about 31 wide there, so even the 16th beside the 15th has room.
  it('keep every fixed day on the wide chart', () => {
    const days = dayLabels(paceChart(runningMonth(16, 100_000, 0, 0))).map((label) => label.day)
    expect(days).toEqual([1, 5, 15, 16, 20, 25, 30])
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

  // Rp4.250.000 on the 30th of 30 against Rp3.825.000 last month: both totals end up at the
  // right edge, at nearly the same height.
  it('keeps today’s total off last month’s total at the month’s end', () => {
    switchLang('id')
    const chart = paceChart(runningMonth(30, 141_667, 0, 0), 'IDR', runningMonth(30, 127_500, 0, 0), 30)
    const now = totalBox(chart, 'pace-now')
    const last = totalBox(chart, 'pace-last-total')
    const fontSize = Number(chart.get('[data-test=pace-now]').attributes('font-size'))
    const isAcross = now.left < last.right && last.left < now.right
    expect(isAcross && Math.abs(now.y - last.y) < fontSize).toBe(false)
    expect(Math.max(now.y, last.y)).toBeLessThanOrEqual(HIGH)
  })

  // A total moved under its point can sit across a line: it is drawn after both lines, ringed
  // in the card's colour, so the line goes behind it.
  it('draws both totals over the lines, each with a halo', () => {
    const chart = paceChart(spiked)
    const drawn = chart.findAll('path, text').map((element) => element.attributes('data-test') ?? '')
    expect(drawn.indexOf('pace-last-total')).toBeGreaterThan(drawn.lastIndexOf(''))
    for (const total of ['pace-now', 'pace-last-total']) {
      expect(chart.get(`[data-test=${total}]`).attributes('paint-order')).toBe('stroke')
    }
  })

  it('hides last month’s total with its line', () => {
    const chart = mount(PaceChart, {
      props: {
        thisMonth: spiked,
        lastMonth: runningMonth(30, 400_000_000, 0, 0),
        daysInMonth: 31,
        currency: 'IDR',
        label: 'pace',
        isLastMonthHidden: true,
      },
    })
    expect(chart.get('[data-test=pace-last-total]').element.parentElement?.classList).toContain('opacity-0')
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

  // 1.005 * 100 is 100.4999… in floating point: a half must still round up, as Intl does.
  it('rounds a halfway amount up', () => {
    expect(formatCompact(1_005_000)).toBe('Rp1.01m')
    switchLang('id')
    expect(formatCompact(2_005_000)).toBe('Rp2,01 jt')
    expect(formatCompact(1_015_000_000)).toBe('Rp1,02 M')
  })

  // 999,996,000 shows as 1,000.00 million once rounded, which is a billion.
  it('says an amount that rounds up to a billion in billions', () => {
    expect(formatCompact(999_996_000)).toBe('Rp1bn')
    expect(formatCompact(999_000_000)).toBe('Rp999m')
  })
})
