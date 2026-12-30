// The bell (D142): the count adds the unseen release to Ava's unread notices and reads "9+"
// past nine; a failed load leaves a bare bell, never an error; opening marks read only up to
// the newest notice shown; the button says its count to a screen reader; the panel words each
// kind in the reader's language, from its values, with the payer by the Pembayaran rule; the
// admin's announcements come first, in the reader's language or its fallback.
import { RouterLinkStub, flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import {
  NOTICE_KINDS,
  bell,
  closeBell,
  loadBell,
  openBell,
  unreadCount,
  type BellAnnouncement,
  type BellNotice,
} from '@/lib/bell'
import { i18n } from '@/i18n'
import { LANGS, saveSeenRelease } from '@/lib/preferences'
import { LATEST } from '@/lib/whatsNew'
import BellButton from '@/components/bell/BellButton.vue'
import BellPanel from '@/components/bell/BellPanel.vue'
import HomeHero from '@/components/home/HomeHero.vue'
import { whatsNew } from '@/lib/whatsNew'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const STUBS = { stubs: { RouterLink: RouterLinkStub } }

const FREEZE_DAYS = { frozen_on: '2027-02-04', deleted_on: '2027-03-06' }

function notice(kind: BellNotice['kind'], values: BellNotice['values'] = {}, isRead = false): BellNotice {
  return { notice_id: kind, kind, values, created_at: '2026-12-28T09:00:00Z', is_read: isRead, payer: null }
}

function announcement(overrides: Partial<BellAnnouncement> = {}): BellAnnouncement {
  return {
    announcement_id: 'a1',
    kind: 'big',
    texts: { id: { title: 'Fitur baru', body: 'Coba di web.' }, en: null, ja: null },
    published_at: '2026-12-28T11:00:00Z',
    ends_at: null,
    is_read: false,
    ...overrides,
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  window.localStorage.clear()
  document.body.innerHTML = ''
  whatsNew.isOpen = false
  Object.assign(bell, {
    isOn: true,
    notices: [],
    announcements: [],
    unread: 0,
    isLoaded: false,
    hasFailed: false,
    isOpen: false,
  })
})

describe('the count', () => {
  it('adds the unseen release to the unread notices', () => {
    bell.unread = 2
    expect(unreadCount()).toBe(3)
    saveSeenRelease(LATEST.id)
    expect(unreadCount()).toBe(2)
  })

  it('is no count at all when the bell could not load', async () => {
    vi.mocked(api.getJson).mockRejectedValue(new Error('offline'))
    await loadBell()
    expect(unreadCount()).toBeNull()
  })

  it('reads 9+ past nine on the button', () => {
    const button = mount(BellButton, { props: { count: 12, isOpen: false } })
    expect(button.get('[data-test=bell-count]').text()).toBe('9+')
  })

  it('says the count to a screen reader', () => {
    const button = mount(BellButton, { props: { count: 3, isOpen: false } })
    expect(button.get('[data-test=bell]').attributes('aria-label')).toBe('Notifications, 3 unread')
    expect(button.get('[data-test=bell]').attributes('aria-haspopup')).toBe('dialog')
  })

  it('shows a bare bell with nothing unread, or no count', () => {
    for (const count of [0, null]) {
      const button = mount(BellButton, { props: { count, isOpen: false } })
      expect(button.find('[data-test=bell-count]').exists()).toBe(false)
      expect(button.get('[data-test=bell]').attributes('aria-label')).toBe('Notifications')
    }
  })
})

describe('opening the panel', () => {
  it('marks read only up to the newest notice it shows', () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'seen' })
    bell.notices = [
      { ...notice('plan_extra_day'), created_at: '2026-12-28T10:00:00.123456Z' },
      notice('plan_ends_soon'),
    ]
    bell.unread = 2
    openBell()
    expect(api.postJson).toHaveBeenCalledWith('/api/bell/seen', { up_to: '2026-12-28T10:00:00.123456Z' })
    expect(bell.unread).toBe(0)
  })

  it('marks read up to an announcement newer than every notice', () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'seen' })
    bell.notices = [notice('plan_extra_day')]
    bell.announcements = [announcement({ published_at: '2026-12-28T11:00:00Z' })]
    bell.unread = 2
    openBell()
    expect(api.postJson).toHaveBeenCalledWith('/api/bell/seen', { up_to: '2026-12-28T11:00:00Z' })
  })

  it("clears the announcements' dots on closing too", () => {
    bell.announcements = [announcement()]
    closeBell()
    expect(bell.announcements[0]?.is_read).toBe(true)
  })

  it('sends nothing when nothing is unread', () => {
    bell.notices = [notice('plan_extra_day', {}, true)]
    openBell()
    expect(api.postJson).not.toHaveBeenCalled()
  })

  it('keeps the dots while open and clears them on closing', () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'seen' })
    bell.notices = [notice('plan_extra_day')]
    bell.unread = 1
    openBell()
    expect(bell.notices[0]?.is_read).toBe(false)
    closeBell()
    expect(bell.notices[0]?.is_read).toBe(true)
  })

  it('loads again if marking seen fails, so the count is right', async () => {
    vi.mocked(api.postJson).mockRejectedValue(new Error('offline'))
    vi.mocked(api.getJson).mockResolvedValue({ notices: [notice('plan_extra_day')], announcements: [], unread: 1 })
    bell.notices = [notice('plan_extra_day')]
    bell.unread = 1
    openBell()
    await flushPromises()
    expect(bell.unread).toBe(1)
  })
})

describe('the panel', () => {
  function panel(notices: BellNotice[], hasFailed = false, announcements: BellAnnouncement[] = []) {
    return mount(BellPanel, {
      props: { notices, announcements, release: LATEST, isReleaseUnread: true, hasFailed },
      attachTo: document.body,
      global: STUBS,
    })
  }

  it('words every kind there is, with no key left showing', () => {
    const values = { months: 3, ends_on: '2027-01-31', ...FREEZE_DAYS, returned_on: '2027-02-05' }
    panel(NOTICE_KINDS.map((kind) => notice(kind, values)))
    const text = document.body.textContent ?? ''
    expect(document.querySelectorAll('[data-test=bell-notice]')).toHaveLength(NOTICE_KINDS.length)
    expect(text).not.toContain('bell.kinds')
    expect(text).not.toMatch(/\{[a-z_]+\}/)
  })

  it('names no relative day in any kind, in any language, as a notice stays for weeks', () => {
    const relativeDays = /hari ini|besok|kemarin|today|tomorrow|yesterday|今日|明日|昨日/i
    for (const lang of LANGS) {
      for (const kind of NOTICE_KINDS) {
        for (const part of ['title', 'note'] as const) {
          const words = i18n.global.t(`bell.kinds.${kind}.${part}`, {}, { locale: lang })
          expect(words, `${lang} ${kind} ${part}`).not.toMatch(relativeDays)
        }
      }
    }
  })

  it.each([
    'plan_ends_soon',
    'plan_ends_today',
    'plan_extra_day',
    'plan_freezes_tomorrow',
    'plan_deletion_soon',
  ] as const)('names the freeze and the deletion by their dates in full (%s)', (kind) => {
    panel([notice(kind, { ends_on: '2027-01-31', ...FREEZE_DAYS })])
    expect(document.body.textContent).toContain('4 February 2027')
    expect(document.body.textContent).toContain('6 March 2027')
  })

  it.each(['payment_rejected', 'payment_undone'] as const)(
    'names the new deletion day only while the account is frozen (%s)',
    (kind) => {
      panel([notice(kind, { deleted_on: '2027-03-06' }), notice(kind)])
      const [frozen, open] = document.querySelectorAll('[data-test=bell-notice]')
      expect(frozen?.textContent).toContain('Your account is frozen. If it isn’t paid, it is deleted on 6 March 2027.')
      expect(open?.textContent).not.toContain('frozen')
    },
  )

  it('says until which day they can record', () => {
    panel([notice('plan_started', { ends_on: '2027-01-31' })])
    expect(document.body.textContent).toContain('runs until 31 January 2027')
  })

  it('says a frozen account is open now and from when to when its paid days run (D160)', () => {
    panel([notice('plan_active_again', { first_day: '2027-01-04', ends_on: '2027-02-03' })])
    expect(document.body.textContent).toContain('Open now. Your paid days run from 4 January 2027 to 3 February 2027.')
  })

  it('says a length as Paket does, a year as one year', () => {
    panel([notice('payment_approved', { months: 12 }), notice('payment_approved', { months: 3 })])
    expect(document.body.textContent).toContain('Pribadi for 1 year is approved')
    expect(document.body.textContent).toContain('Pribadi for 3 months is approved')
  })

  it('says on which day money was sent back, and for which length', () => {
    panel([notice('payment_returned', { months: 3, returned_on: '2027-04-02' })])
    expect(document.body.textContent).toContain('Pribadi, 3 months, was sent back on 2 April 2027')
  })

  it("names the admin's payer by the Pembayaran rule", () => {
    const payer = { tag: '3f2a6c', yosan_username: null, display_name: 'Citra Contoh', telegram_username: 'citra' }
    panel([{ ...notice('proof_waiting', { months: 3 }), payer }])
    expect(document.body.textContent).toContain('Telegram: Citra Contoh @citra · #3f2a6c sent a proof for 3 months')
  })

  it('says "Someone" for a payer whose account is gone', () => {
    panel([notice('proof_waiting', { months: 3 })])
    expect(document.body.textContent).toContain('Someone sent a proof for 3 months')
  })

  it('leads each notice to its page', () => {
    const shown = panel([notice('payment_approved', { months: 1 }), notice('proof_waiting', { months: 1 })])
    const links = shown.findAllComponents(RouterLinkStub).map((link) => link.props('to'))
    expect(links).toEqual([{ name: 'plan' }, { name: 'payments' }])
  })

  it('marks the unread ones for a screen reader too', () => {
    panel([notice('plan_extra_day'), notice('plan_ends_soon', {}, true)])
    expect(document.querySelectorAll('[data-test=bell-unread]')).toHaveLength(1)
    expect(document.querySelector('[data-test=bell-unread]')?.textContent).toContain('Unread')
  })

  it('opens what is new from the release item', async () => {
    const shown = panel([])
    ;(document.querySelector('[data-test=bell-release]') as HTMLButtonElement).click()
    expect(shown.emitted('open-release')).toHaveLength(1)
  })

  it('says it could not load, and still offers the release', () => {
    panel([], true)
    expect(document.querySelector('[data-test=bell-failed]')?.getAttribute('role')).toBe('status')
    expect(document.querySelector('[data-test=bell-release]')).not.toBeNull()
    expect(document.querySelector('[data-test=bell-empty]')).toBeNull()
  })

  it("shows the admin's announcements first, in the reader's language", () => {
    const english = { title: 'New feature', body: 'Try it on the web.' }
    const texts = { id: { title: 'Fitur baru', body: 'Coba di web.' }, en: english, ja: null }
    panel([notice('plan_extra_day')], false, [announcement({ texts })])
    const items = document.querySelectorAll('li')
    expect(items[0]?.textContent).toContain('New feature')
    expect(items[0]?.querySelector('[data-test=bell-unread]')).not.toBeNull()
  })

  it("falls back to Indonesian when the reader's language was not written", () => {
    panel([], false, [announcement()])
    expect(document.querySelector('[data-test=bell-announcement]')?.textContent).toContain('Fitur baru')
    expect(document.querySelector('[data-test=bell-empty]')).toBeNull()
  })

  it('says when a maintenance one ends', () => {
    panel([], false, [announcement({ kind: 'maintenance', ends_at: '2026-12-28T15:00:00Z' })])
    expect(document.querySelector('[data-test=bell-announcement]')?.textContent).toContain('Until ')
  })

  it('closes with its button', () => {
    const shown = panel([])
    ;(document.querySelector('[data-test=bell-close]') as HTMLButtonElement).click()
    expect(shown.emitted('close')).toHaveLength(1)
  })
})

describe("Home's bell", () => {
  it('opens the notices with their count while the bell is on', async () => {
    bell.unread = 2
    saveSeenRelease(LATEST.id)
    const hero = mount(HomeHero, { props: { name: 'Rina Contoh' } })
    expect(hero.get('[data-test=bell-count]').text()).toBe('2')
    await hero.get('[data-test=bell]').trigger('click')
    expect(bell.isOpen).toBe(true)
    expect(whatsNew.isOpen).toBe(false)
  })

  it('shows no bell to someone not let in yet', () => {
    bell.isOn = false
    const hero = mount(HomeHero, { props: { name: 'Rina Contoh' } })
    expect(hero.find('[data-test=bell]').exists()).toBe(false)
  })
})
