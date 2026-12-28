// Businesses (boards Businesses, BusinessesAdmin, BusinessesSuccess, BusinessesEmpty,
// DesktopBusinessesError): making one is the admin's alone for now, and everyone else sees
// why (the web back end refuses them too); one just made drops in first, marked; a refusal
// says why; an owner's invite link copies, or is selected when the browser won't copy.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { session } from '@/lib/session'
import type { Business } from '@/lib/types'
import InviteLink from '@/components/businesses/InviteLink.vue'
import BusinessesPage from '@/pages/BusinessesPage.vue'

const WARUNG: Business = {
  business_id: 'b1',
  name: 'Warung Contoh',
  role: 'owner',
  business_status: 'approved',
  membership_status: 'approved',
  invites_open: true,
}
const KEDAI: Business = { ...WARUNG, business_id: 'b2', name: 'Kedai Teh', business_status: 'pending' }

async function pageFor(isAdmin: boolean, businesses: Business[] = []) {
  vi.spyOn(api, 'getJson').mockResolvedValue({ businesses })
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

describe('a business just made', () => {
  async function made() {
    const page = await pageFor(true, [WARUNG])
    vi.mocked(api.getJson).mockResolvedValue({ businesses: [WARUNG, KEDAI] })
    vi.spyOn(api, 'postJson').mockResolvedValue({ business_id: 'b2', business_status: 'pending' })
    await page.get('[data-test=business-name]').setValue('Kedai Teh')
    await page.get('form').trigger('submit')
    await flushPromises()
    return page
  }

  it('says it was made and waits for the admin', async () => {
    expect((await made()).get('[role=status]').text()).toContain('Created')
  })

  it('drops in first, marked as new', async () => {
    const rows = (await made()).findAll('li')
    expect(rows[0]!.attributes('data-test')).toBe('business-new')
    expect(rows[0]!.text()).toContain('Kedai Teh')
  })
})

describe('a business Ava refused to make', () => {
  it('says why, where it was asked', async () => {
    const page = await pageFor(true)
    vi.spyOn(api, 'postJson').mockRejectedValue(new api.ApiError(503, 'overloaded'))
    await page.get('[data-test=business-name]').setValue('Kedai Mie')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(page.get('[role=alert]').text()).toContain('overloaded')
  })
})

describe('no businesses yet', () => {
  it('shows the empty card', async () => {
    expect((await pageFor(false)).find('[data-test=empty-state]').exists()).toBe(true)
  })
})

describe("an owner's invite link", () => {
  async function linked() {
    vi.spyOn(api, 'postJson').mockResolvedValue({ link: 'https://t.me/yosan_bot?start=join_x' })
    const shown = mount(InviteLink, { props: { businessId: 'b1' }, attachTo: document.body })
    await shown.get('[data-test=invite-make]').trigger('click')
    await flushPromises()
    return shown
  }

  it('says Tersalin once copied', async () => {
    Object.assign(navigator, { clipboard: { writeText: vi.fn().mockResolvedValue(undefined) } })
    const shown = await linked()
    await shown.get('[data-test=invite-copy]').trigger('click')
    await flushPromises()
    expect(shown.get('[data-test=invite-copy]').text()).toBe('Copied')
    shown.unmount()
  })

  it('is selected for copying by hand when the browser refuses', async () => {
    Object.assign(navigator, { clipboard: { writeText: vi.fn().mockRejectedValue(new Error('denied')) } })
    const shown = await linked()
    const field = shown.get('[data-test=invite-link]').element as HTMLInputElement
    await shown.get('[data-test=invite-copy]').trigger('click')
    await flushPromises()
    expect(field.selectionEnd! - field.selectionStart!).toBe(field.value.length)
    expect(shown.get('[data-test=invite-copy]').text()).toBe('Copy')
    shown.unmount()
  })
})

describe('an invite in a business made after plans started (D131)', () => {
  it('says inviting isn’t open yet, not that Yosan is unreachable', async () => {
    vi.spyOn(api, 'postJson').mockRejectedValue(new api.ApiError(403, 'invites_off'))
    const shown = mount(InviteLink, { props: { businessId: 'b1' } })
    await shown.get('[data-test=invite-make]').trigger('click')
    await flushPromises()
    const [problem] = shown.emitted('problem')?.[0] ?? []
    expect(problem).toContain('isn’t open for this business yet')
  })

  it('offers no invite button at all', async () => {
    const page = await pageFor(false, [{ ...WARUNG, invites_open: false }])
    expect(page.find('[data-test=invite-make]').exists()).toBe(false)
  })

  it('is offered while the business can still invite', async () => {
    const page = await pageFor(false, [WARUNG])
    expect(page.find('[data-test=invite-make]').exists()).toBe(true)
  })
})
