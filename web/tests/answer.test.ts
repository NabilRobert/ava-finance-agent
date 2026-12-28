// How Yosan's answers read on the Ask page: markdown as formatting, figures as a table.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import AnswerBody from '@/components/ask/AnswerBody.vue'
import { type AnswerBlock, type EntryHeader, answerBlocks } from '@/lib/answer'
import { type DayStyle, localDay } from '@/lib/answerFigures'
import type { Lang } from '@/lib/preferences'

const HEADER: EntryHeader = ['Entry', 'Date', 'Amount']
const CITATION = '[entry:2f3a4b5c-0000-4000-8000-000000000001]'
const TODAY = new Date(2026, 11, 7)

function blocks(answer: string, isDone = true): AnswerBlock[] {
  return answerBlocks(answer, HEADER, 'en', isDone)
}

describe('answer blocks', () => {
  it('turns bold and italics into formatting, without the markdown marks', () => {
    expect(blocks('You spent **Rp35.000** on *kopi*.')).toEqual([
      {
        kind: 'paragraph',
        parts: [
          { text: 'You spent ', isBold: false, isItalic: false, isCode: false },
          { text: 'Rp35.000', isBold: true, isItalic: false, isCode: false },
          { text: ' on ', isBold: false, isItalic: false, isCode: false },
          { text: 'kopi', isBold: false, isItalic: true, isCode: false },
          { text: '.', isBold: false, isItalic: false, isCode: false },
        ],
      },
    ])
  })

  it('bolds Japanese, which has no spaces around the marks', () => {
    const [paragraph] = answerBlocks('食費は**¥3,050**です。', HEADER, 'ja')
    expect(paragraph).toMatchObject({
      kind: 'paragraph',
      parts: [{ text: '食費は' }, { text: '¥3,050', isBold: true }, { text: 'です。' }],
    })
  })

  it('makes a list of entries a table with entry, date and amount columns', () => {
    const [, table] = blocks(`Two kopi:\n\n- Fore | 3 Dec | Rp38.000 ${CITATION}\n- Kopi Kenangan | 5 Dec | Rp32.000`)
    expect(table).toEqual({
      kind: 'table',
      header: HEADER,
      rows: [
        ['Fore', '3 Dec', 'Rp38.000'],
        ['Kopi Kenangan', '5 Dec', 'Rp32.000'],
      ],
      isAmount: [false, false, true],
    })
  })

  it('makes a list of totals a table without a header', () => {
    const [table] = blocks('- Makan: Rp185.000\n- **Transport**: Rp 7.500')
    expect(table).toMatchObject({
      header: null,
      rows: [
        ['Makan', 'Rp185.000'],
        ['Transport', 'Rp7.500'],
      ],
    })
  })

  it('keeps a list whose lines are not all figures as a list', () => {
    const [list] = blocks('- Makan is up\n- Kopi: Rp35.000')
    expect(list?.kind).toBe('list')
  })

  it('numbers a numbered list and indents a nested one', () => {
    const [list] = blocks('1. kopi\n   - susu\n2. bensin')
    expect(list).toMatchObject({
      kind: 'list',
      items: [
        { marker: '1.', depth: 0 },
        { marker: '•', depth: 1 },
        { marker: '2.', depth: 0 },
      ],
    })
  })

  it('keeps a markdown table, its first row as the header', () => {
    const [table] = blocks('| Category | Total |\n|---|---|\n| Makan | Rp185.000 |')
    expect(table).toMatchObject({ header: ['Category', 'Total'], rows: [['Makan', 'Rp185.000']] })
  })

  it('shows a link by its words, never its address', () => {
    const [paragraph] = blocks('See [your entries](https://evil.example/steal).')
    expect(JSON.stringify(paragraph)).not.toContain('evil.example')
  })

  it('holds back a list line still being written while streaming', () => {
    const shown = blocks('Spent:\n\n- Makan: Rp185.000\n- Transp', false)
    expect(shown[1]).toMatchObject({ kind: 'table', rows: [['Makan', 'Rp185.000']] })
  })

  it('holds back a half-written citation and an unclosed bold while streaming', () => {
    expect(JSON.stringify(blocks('You bought kopi [entry:2f3a4b5c-00', false))).not.toContain('[entry')
    expect(JSON.stringify(blocks('You spent **Rp41', false))).not.toContain('**')
  })

  it('takes out holding citations, finished or half-written', () => {
    const done = blocks('Emas Rp15.000.004 [holding:2f3a4b5c-0000-4000-8000-000000000001]', true)
    expect(JSON.stringify(done)).not.toContain('[holding')
    expect(JSON.stringify(blocks('Emas Rp15.000.004 [holding:2f3a', false))).not.toContain('[hold')
  })
})

const inWords = (lang: Lang): DayStyle => ({ lang, isNumeric: false })

describe('days in a table', () => {
  it('are written as DD/MM/YY on a phone, in every language', () => {
    for (const lang of ['en', 'id', 'ja'] as const) {
      expect(localDay('3 Dec', { lang, isNumeric: true }, TODAY)).toBe('03/12/26')
    }
    expect(localDay('3 Dec 2025', { lang: 'id', isNumeric: true }, TODAY)).toBe('03/12/25')
    expect(localDay('yesterday', { lang: 'id', isNumeric: true }, TODAY)).toBe('yesterday')
  })

  it('read in the page language', () => {
    expect(localDay('3 Dec', inWords('en'), TODAY)).toBe('3 Dec')
    expect(localDay('3 Dec', inWords('id'), TODAY)).toBe('3 Des')
    expect(localDay('3 Dec', inWords('ja'), TODAY)).toBe('12月3日')
  })

  it('keep their year when Yosan gave one', () => {
    expect(localDay('3 Dec 2025', inWords('en'), TODAY)).toBe('3 Dec 2025')
    expect(localDay('3 Dec 2025', inWords('ja'), TODAY)).toBe('2025年12月3日')
  })

  it('leave anything else as written', () => {
    expect(localDay('yesterday', inWords('en'), TODAY)).toBe('yesterday')
  })
})

describe('the answer on the page', () => {
  it('draws a list of entries as a table with the amounts on the right', () => {
    const page = mount(AnswerBody, {
      props: {
        answer: '**Rp70.000** on kopi.\n\n- Fore | 3 Dec | Rp38.000\n- Kenangan | 5 Dec | Rp32.000',
        isDone: true,
      },
    })
    expect(page.get('[data-test=answer-paragraph]').text()).toBe('Rp70.000 on kopi.')
    const cells = page.findAll('[data-test=answer-table] tbody td')
    expect(cells.map((cell) => cell.text())).toEqual(['Fore', '3 Dec', 'Rp38.000', 'Kenangan', '5 Dec', 'Rp32.000'])
    expect(cells[2]?.classes()).toContain('text-right')
    expect(page.text()).not.toContain('**')
  })

  it('shows text that looks like HTML as written, never as markup', () => {
    const page = mount(AnswerBody, { props: { answer: 'A&W <b>bold</b> <img src=x onerror=alert(1)>', isDone: true } })
    expect(page.find('img').exists()).toBe(false)
    expect(page.find('p b').exists()).toBe(false)
    expect(page.text()).toContain('<b>bold</b>')
  })
})

describe('a table wider than the answer card', () => {
  const TABLE = '- Kopi susu gula aren dua gelas | 3 Dec | Rp38.000\n- Kenangan | 5 Dec | Rp32.000'

  // jsdom lays nothing out, so the scrolling box is given its sizes by hand.
  function boxSized(scrollWidth: number, clientWidth: number, scrollLeft = 0): void {
    Object.defineProperty(HTMLElement.prototype, 'scrollWidth', { configurable: true, value: scrollWidth })
    Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, value: clientWidth })
    Object.defineProperty(HTMLElement.prototype, 'scrollLeft', {
      configurable: true,
      writable: true,
      value: scrollLeft,
    })
  }

  afterEach(() => boxSized(0, 0))

  it('scrolls sideways as a whole, in a labelled box keyboard users can reach', () => {
    const page = mount(AnswerBody, { props: { answer: TABLE, isDone: true } })
    const scroller = page.get('[data-test=answer-table-scroller]')
    expect(scroller.classes()).toContain('overflow-x-auto')
    expect(scroller.attributes('role')).toBe('region')
    expect(scroller.attributes('tabindex')).toBe('0')
    expect(scroller.find('[data-test=answer-table]').exists()).toBe(true)
  })

  it('shows a fade on the right while there is more to see', async () => {
    boxSized(420, 260)
    const page = mount(AnswerBody, { props: { answer: TABLE, isDone: true } })
    await nextTick()
    expect(page.find('[data-test=answer-table-fade]').exists()).toBe(true)
  })

  it('drops the fade once scrolled to the end', async () => {
    boxSized(420, 260)
    const page = mount(AnswerBody, { props: { answer: TABLE, isDone: true } })
    boxSized(420, 260, 160)
    await page.get('[data-test=answer-table-scroller]').trigger('scroll')
    expect(page.find('[data-test=answer-table-fade]').exists()).toBe(false)
  })

  it('shows no fade when the table fits', () => {
    boxSized(260, 260)
    const page = mount(AnswerBody, { props: { answer: TABLE, isDone: true } })
    expect(page.find('[data-test=answer-table-fade]').exists()).toBe(false)
  })

  // A 390px phone gives the table 271px; at full size Entry · Date · Amount needs 332, which
  // hid the amounts under the fade. Measured in a browser: these two classes make it fit.
  it('fits Entry, Date and Amount on a phone: smaller text, and a name that wraps narrower', () => {
    const page = mount(AnswerBody, { props: { answer: TABLE, isDone: true } })
    expect(page.get('[data-test=answer-table]').classes()).toContain('max-sm:text-[15px]')
    const name = page.get('[data-test=answer-table] tbody td')
    expect(name.classes()).toEqual(expect.arrayContaining(['min-w-20', 'sm:min-w-36']))
    expect(name.classes()).not.toContain('min-w-36')
  })
})
