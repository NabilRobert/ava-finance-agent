// The scope picker (board ScopeSwitch): a bottom sheet on a phone and a menu on a desktop,
// with the same choices; picking one switches every page to it, a business still waiting
// can't be picked, and only the admin is offered "Buat usaha".
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import ScopeSwitch from '@/layout/ScopeSwitch.vue'
import { session } from '@/lib/session'
import type { Business } from '@/lib/types'
import { createAvaRouter } from '@/router'

const WARUNG: Business = {
  business_id: 'b1',
  name: 'Warung Contoh',
  role: 'owner',
  business_status: 'approved',
  membership_status: 'approved',
  invites_open: true,
}
const KEDAI: Business = { ...WARUNG, business_id: 'b2', name: 'Kedai Teh', business_status: 'pending' }

function onScreen(isPhone: boolean): void {
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: isPhone && query.includes('max-width') }))
}

async function opened(isPhone: boolean, isAdmin = false) {
  onScreen(isPhone)
  session.me = { signed_in: true, status: 'approved', is_admin: isAdmin, bot_username: null, bot_id: null }
  session.businesses = [WARUNG, KEDAI]
  session.businessId = null
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/')
  const shown = mount(ScopeSwitch, { global: { plugins: [router] }, attachTo: document.body })
  await shown.get('[data-test=scope-switch]').trigger('click')
  await vi.dynamicImportSettled() // the sheet loads when first opened
  await flushPromises()
  return { shown, router }
}

afterEach(() => {
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
  session.me = null
  session.businesses = []
  session.businessId = null
})

describe('the scope picker', () => {
  it('opens as a bottom sheet on a phone', async () => {
    await opened(true)
    expect(document.querySelector('[role=dialog][aria-modal=true]')).not.toBeNull()
  })

  it('opens as a menu on a desktop', async () => {
    const { shown } = await opened(false)
    expect(shown.find('[role=dialog]').exists()).toBe(true)
    expect(document.querySelector('[aria-modal=true]')).toBeNull()
  })

  it('switches to a business picked there', async () => {
    const { shown } = await opened(false)
    await shown.get('[data-test=scope-b1]').trigger('click')
    expect(session.businessId).toBe('b1')
    expect(shown.get('[data-test=scope-switch]').text()).toContain('Warung Contoh')
  })

  it('lists a business still waiting without letting it be picked', async () => {
    const { shown } = await opened(false)
    expect(shown.find('[data-test=scope-b2]').exists()).toBe(false)
    expect(shown.text()).toContain('Kedai Teh')
  })

  it('offers "Buat usaha" to the admin only', async () => {
    expect((await opened(false)).shown.find('[data-test=scope-create]').exists()).toBe(false)
    document.body.innerHTML = ''
    const { shown, router } = await opened(false, true)
    await shown.get('[data-test=scope-create]').trigger('click')
    await vi.dynamicImportSettled()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/businesses')
  })
})
