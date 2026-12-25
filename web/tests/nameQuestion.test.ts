// D112: a bare amount's question on the web, the line Telegram and WhatsApp send.
import { afterEach, describe, expect, it } from 'vitest'
import { i18n } from '@/i18n'
import { nameWaitNote } from '@/lib/nameQuestion'

describe('nameWaitNote', () => {
  afterEach(() => {
    i18n.global.locale.value = 'id'
  })

  it('asks what a bare amount was for, with an example built from the amount typed', () => {
    i18n.global.locale.value = 'id'
    const note = nameWaitNote('needs_name', '  25rb ')
    expect(note?.text).toBe('25rb untuk apa? Balas namanya, misalnya kopi. Lain kali bisa langsung: kopi 25rb')
  })

  it('builds the example in the reader language', () => {
    i18n.global.locale.value = 'en'
    expect(nameWaitNote('needs_name', 'Rp 50rb')?.text).toContain('coffee Rp 50rb')
  })

  it('says the amount was not noted after batal', () => {
    i18n.global.locale.value = 'id'
    expect(nameWaitNote('name_cancelled', 'batal')?.text).toBe('Oke, jumlah itu tidak kucatat.')
  })

  it('leaves every other status to the usual notes', () => {
    expect(nameWaitNote('not_an_entry', 'halo')).toBeNull()
  })
})
