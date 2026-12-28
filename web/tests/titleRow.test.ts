// A phone title beside its buttons or on a row of its own (lib/titleRow.ts): the widths are
// the 360 px header's (two 20 px sides, three 44 px buttons, 12 px gaps).
import { describe, expect, it } from 'vitest'
import { isTitleOnItsOwnRow } from '@/lib/titleRow'

const PHONE_ROW = { rowWidth: 320, otherWidths: [44, 44, 44], gap: 12 }

describe("a phone page's title", () => {
  it('stays beside the buttons when it fits there', () => {
    expect(isTitleOnItsOwnRow({ ...PHONE_ROW, titleWidth: 70 })).toBe(false) // "Akun"
  })

  it('takes a row of its own when the whole of it does not fit', () => {
    expect(isTitleOnItsOwnRow({ ...PHONE_ROW, titleWidth: 195 })).toBe(true) // "Pengumuman"
  })

  it('fits exactly in the room the buttons and their gaps leave', () => {
    const besideRoom = 320 - 3 * 44 - 3 * 12
    expect(isTitleOnItsOwnRow({ ...PHONE_ROW, titleWidth: besideRoom })).toBe(false)
    expect(isTitleOnItsOwnRow({ ...PHONE_ROW, titleWidth: besideRoom + 1 })).toBe(true)
  })

  it('has more room when a button is hidden', () => {
    expect(isTitleOnItsOwnRow({ ...PHONE_ROW, otherWidths: [44, 44], titleWidth: 195 })).toBe(false)
  })
})
