// The admin pages' one name rule (D144), the web's half of src/ava/people/shown_names.py:
// Yosan username first, then Telegram's name and @name, then the tag, each labelled.
import { describe, expect, it } from 'vitest'
import { shownNameLine } from '@/lib/shownNames'

const CITRA = { tag: 'a1b2c3', yosan_username: 'citra2', display_name: 'Citra', telegram_username: 'citra_tg' }

describe('the name the admin sees', () => {
  it('puts the Yosan username first, labelled apart from Telegram’s', () => {
    expect(shownNameLine(CITRA)).toBe('Yosan: citra2 · Telegram: Citra @citra_tg · #a1b2c3')
  })

  it('shows only the tag for someone whose agreement hides their names', () => {
    expect(shownNameLine({ tag: 'a1b2c3', yosan_username: null, display_name: null, telegram_username: null })).toBe(
      '#a1b2c3',
    )
  })

  it('never lets a line break in a Telegram name start a line of its own', () => {
    expect(shownNameLine({ ...CITRA, yosan_username: null, display_name: 'Citra\nAdmin:  ok' })).toBe(
      'Telegram: Citra Admin: ok @citra_tg · #a1b2c3',
    )
  })
})
