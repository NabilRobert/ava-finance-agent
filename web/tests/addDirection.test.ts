// The write box's spending-or-income switch: Otomatis (the default) sends no direction, so
// the words decide; a pick goes with the message and wins over them.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import AddEntry from '@/components/add/AddEntry.vue'

afterEach(() => vi.restoreAllMocks())

async function written(pick: string | null) {
  const post = vi.spyOn(api, 'postJson').mockResolvedValue({ status: 'not_an_entry' })
  const box = mount(AddEntry, { props: { businessId: null } })
  if (pick) {
    const option = box.findAll('[role=radio]').find((each) => each.text() === pick)!
    await option.trigger('click')
  }
  await box.get('#entry-text').setValue('kopi 35rb')
  await box.get('form').trigger('submit')
  return post.mock.calls[0]![1] as Record<string, unknown>
}

describe('spending or income in the write box', () => {
  it('sends no direction on Otomatis, so the words decide', async () => {
    expect(await written(null)).not.toHaveProperty('direction')
  })

  it('sends the pick with the message', async () => {
    expect(await written('Income')).toMatchObject({ text: 'kopi 35rb', direction: 'income' })
  })
})
