// Making a business is the admin's alone for now: everyone else sees why, and no form or
// "Create a business" button (the web back end refuses them too).
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { session } from '@/lib/session'
import BusinessesPage from '@/pages/BusinessesPage.vue'

async function pageFor(isAdmin: boolean) {
  vi.spyOn(api, 'getJson').mockResolvedValue({ businesses: [] })
  session.me = { signed_in: true, status: 'approved', is_admin: isAdmin, bot_username: null, bot_id: null }
  const page = mount(BusinessesPage)
  await flushPromises()
  return page
}

afterEach(() => {
  vi.restoreAllMocks()
  session.me = null
})

describe('making a business', () => {
  it('is offered to the admin', async () => {
    const page = await pageFor(true)
    expect(page.find('form').exists()).toBe(true)
    expect(page.text()).not.toContain('Only the admin can create a business')
  })

  it('is not offered to anyone else, who is told why', async () => {
    const page = await pageFor(false)
    expect(page.find('form').exists()).toBe(false)
    expect(page.text()).toContain('Only the admin can create a business for now')
  })
})
