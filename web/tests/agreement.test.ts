// The user agreement on the web (D35): its text read into blocks, the screen before Yosan's
// pages, and the public /terms page.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import * as api from '@/lib/api'
import { headingId, outlineOf, readAgreement, spansOf } from '@/lib/agreement'
import App from '@/App.vue'
import AgreementScreen from '@/components/agreement/AgreementScreen.vue'
import { createAvaRouter } from '@/router'
import { i18n, takeOfferedLangs } from '@/i18n'
import type { Me } from '@/lib/types'
import { DEFAULT_STYLE, LANGS } from '@/lib/preferences'
import agreementEn from '@/i18n/en/agreement'
import agreementId from '@/i18n/id/agreement'
import agreementJa from '@/i18n/ja/agreement'

// Japanese switched on for these tests: it is off, not deleted (D154), and they keep it
// working for the day it comes back.
beforeEach(() => takeOfferedLangs(LANGS, 'en'))

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const TEXT = [
  "# Yosan's terms",
  '',
  'Version 1. A paragraph',
  'that wraps.',
  '',
  '## Part 1',
  '- **Your entries:** amount and name,',
  '  kept until you delete them.',
  '- Photos never go to a model.',
].join('\n')

function serve(me: Partial<Me>, version = 1): void {
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/me') return { bot_username: 'ava_bot', bot_id: '42', ...me }
    if (path === '/api/agreement') return { version, language: 'en', text: TEXT }
    return { businesses: [] }
  })
}

async function openApp(me: Partial<Me>, path = '/') {
  serve(me)
  const router = createAvaRouter(createMemoryHistory())
  await router.push(path)
  const app = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  return app
}

async function screen(isNewcomer: boolean, version = 1) {
  serve({}, version)
  const router = createAvaRouter(createMemoryHistory())
  const view = mount(AgreementScreen, { props: { isNewcomer }, global: { plugins: [router] } })
  await flushPromises()
  return view
}

beforeEach(() => vi.clearAllMocks())

describe('reading the agreement text', () => {
  it('turns headings, wrapped paragraphs and continued list items into blocks', () => {
    expect(readAgreement(TEXT)).toEqual([
      { kind: 'heading', level: 1, text: "Yosan's terms" },
      { kind: 'paragraph', text: 'Version 1. A paragraph that wraps.' },
      { kind: 'heading', level: 2, text: 'Part 1' },
      {
        kind: 'list',
        items: ['**Your entries:** amount and name, kept until you delete them.', 'Photos never go to a model.'],
      },
    ])
  })

  it('splits bold from plain text', () => {
    expect(spansOf('Yosan keeps **your entries** safe')).toEqual([
      { text: 'Yosan keeps ', isBold: false },
      { text: 'your entries', isBold: true },
      { text: ' safe', isBold: false },
    ])
  })

  // Leaving for "What is Yosan?" mid sign-up would drop the step (bug 95).
  it('has no "What is Yosan?" in its foot', async () => {
    const view = await screen(true)
    expect(view.find('[data-test=about-link]').exists()).toBe(false)
  })

  it('shows markup in the text as text, never as HTML', async () => {
    vi.mocked(api.getJson).mockResolvedValue({ version: 1, language: 'en', text: '<img src=x onerror=alert(1)>' })
    const router = createAvaRouter(createMemoryHistory())
    const view = mount(AgreementScreen, { props: { isNewcomer: true }, global: { plugins: [router] } })
    await flushPromises()
    expect(view.find('img').exists()).toBe(false)
    expect(view.get('[data-test=agreement-text]').text()).toContain('<img')
  })
})

describe('the agreement before Yosan', () => {
  it('a newcomer who signed in sees the agreement, not the pages', async () => {
    const app = await openApp({ signed_in: true, status: 'unregistered', needs_agreement: true })
    expect(app.get('[data-test=agreement-text]').text()).toContain('Photos never go to a model.')
    expect(app.text()).toContain('Until then, nothing is kept.')
    expect(app.find('nav').exists()).toBe(false)
  })

  it('someone already in Yosan is told the terms changed', async () => {
    const app = await openApp({ signed_in: true, status: 'approved', needs_agreement: true })
    expect(app.text()).toContain('The terms have changed.')
    expect(app.find('nav').exists()).toBe(false)
  })

  it('someone already in Yosan is told what version 4 changed', async () => {
    const view = await screen(false, 4)
    expect(view.get('[data-test=agreement-change]').text()).toContain('New in version 4')
  })

  it('someone already in Yosan is told version 5 shows their @username to the operator', async () => {
    const view = await screen(false, 5)
    expect(view.get('[data-test=agreement-change]').text()).toContain('@username')
  })

  it('someone who still owes version 5 is shown its note under version 6, a correction', async () => {
    const view = await screen(false, 6)
    expect(view.get('[data-test=agreement-change]').text()).toContain('@username')
  })

  it('someone already in Yosan is told what version 11 adds, in one note', async () => {
    const view = await screen(false, 11)
    expect(view.get('[data-test=agreement-change]').text()).toContain('New in version 11')
  })

  it('a newcomer reads the whole agreement without a "what changed" line', async () => {
    const view = await screen(true, 4)
    expect(view.find('[data-test=agreement-change]').exists()).toBe(false)
  })

  it('someone already in Yosan sees the new terms, not an error, though reads are refused', async () => {
    const refused = new api.ApiError(403, 'agreement_needed')
    vi.mocked(api.getJson).mockImplementation(async (path: string) => {
      if (path === '/api/me')
        return { signed_in: true, status: 'approved', needs_agreement: true, bot_username: 'ava_bot', bot_id: '42' }
      if (path === '/api/agreement') return { version: 2, language: 'en', text: TEXT }
      throw refused
    })
    const router = createAvaRouter(createMemoryHistory())
    const app = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    expect(app.text()).toContain('The terms have changed.')
  })

  it('the sign-in page links to the agreement', async () => {
    const app = await openApp({ signed_in: false })
    expect(app.findAll('a[href="/terms"]').length).toBeGreaterThan(0)
  })

  it('changing the language loads the agreement again in that language', async () => {
    await screen(true)
    i18n.global.locale.value = 'ja'
    try {
      await flushPromises()
      expect(vi.mocked(api.getJson)).toHaveBeenLastCalledWith('/api/agreement', { language: 'ja' })
    } finally {
      i18n.global.locale.value = 'en'
    }
  })

  it('/terms shows the agreement to anyone, signed in or not', async () => {
    const app = await openApp({ signed_in: false }, '/terms')
    expect(app.text()).toContain('Photos never go to a model.')
    expect(app.text()).not.toContain('Sign in with Telegram')
  })
})

describe('accepting and declining', () => {
  it('accepting sends the version shown and lets the app reload', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'pending' })
    const view = await screen(true)
    await view.get('[data-test=accept]').trigger('click')
    await flushPromises()
    // with the theme too, for a web sign-up's welcome email (D99): the default, as none was picked
    expect(api.postJson).toHaveBeenCalledWith('/api/agreement', { version: 1, style: DEFAULT_STYLE })
    expect(view.emitted('done')).toHaveLength(1)
  })

  it('a version that changed meanwhile is shown again, not accepted', async () => {
    vi.mocked(api.postJson).mockRejectedValue(new api.ApiError(409, 'the agreement is now version 2'))
    const view = await screen(true)
    await view.get('[data-test=accept]').trigger('click')
    await flushPromises()
    expect(view.text()).toContain('The terms were just updated.')
    expect(view.emitted('done')).toBeUndefined()
  })

  it('a newcomer who declines is signed out and told nothing was kept', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'signed_out' })
    const view = await screen(true)
    await view.get('[data-test=decline]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/logout')
    expect(view.text()).toContain('Nothing was kept.')
  })

  it('someone already in Yosan who declines keeps their data and may delete it', async () => {
    const view = await screen(false)
    await view.get('[data-test=decline]').trigger('click')
    await flushPromises()
    expect(api.postJson).not.toHaveBeenCalled()
    expect(view.text()).toContain('your data stays as it is')
    expect(view.text()).toContain('Delete my data')
  })
})

describe("the terms' table of contents", () => {
  const TERMS = [
    '# Ketentuan Yosan',
    '## Bagian 1: Ketentuan penggunaan',
    '### Apa itu Yosan',
    'Teks.',
    '### Hukum',
    '## Bagian 2: Pemberitahuan privasi',
    '### Hak Anda',
  ].join('\n')

  it('lists each part with its sections, leaving out the title', () => {
    expect(outlineOf(TERMS)).toEqual([
      {
        id: 'bagian-1-ketentuan-penggunaan',
        text: 'Bagian 1: Ketentuan penggunaan',
        sections: [
          { id: 'apa-itu-yosan', text: 'Apa itu Yosan' },
          { id: 'hukum', text: 'Hukum' },
        ],
      },
      {
        id: 'bagian-2-pemberitahuan-privasi',
        text: 'Bagian 2: Pemberitahuan privasi',
        sections: [{ id: 'hak-anda', text: 'Hak Anda' }],
      },
    ])
  })

  it('makes anchors from Japanese headings too', () => {
    expect(headingId('第1部：利用規約')).toBe('第1部-利用規約')
  })
})

describe('the agreement in short', () => {
  it('shows the six parts for the version they were written for', async () => {
    const view = await screen(true, 11)
    expect(view.findAll('[data-test=agreement-summary] h2')).toHaveLength(6)
    expect(view.get('[data-test=agreement-text]').text()).not.toContain('Photos never go to a model.')
  })

  it("reads v8's email on the web, still in v11: the welcome email, the 7 days and Cloudflare's check", async () => {
    const summary = (await screen(true, 11)).get('[data-test=agreement-summary]').text()
    expect(summary).toContain('one welcome email')
    expect(summary).toContain('within 7 days')
    expect(summary).toContain('Cloudflare Turnstile')
    expect(summary).toContain('a record of what Yosan did with each message')
    expect(summary).toContain('your chat with Yosan for 90 days')
  })

  it('names what version 11 adds: the username, payments with their proof, and the 10-year record', async () => {
    const summary = (await screen(true, 11)).get('[data-test=agreement-summary]').text()
    expect(summary).toContain('the username you choose')
    expect(summary).toContain('its proof of transfer, which the operator sees')
    expect(summary).toContain('payment news and plan reminders')
    expect(summary).toContain('kept for 10 years, also after the account is deleted')
  })

  it('says in every language that anyone can sign up, never invite-only (bug 104), nor a free trial', () => {
    const notes = [agreementId, agreementEn, agreementJa].map((words) => words.agreement.summary.about.note)
    for (const untrue of ['undangan', 'invite', '招待', 'Uji coba', 'trial', '試用']) {
      expect(notes.filter((note) => note.includes(untrue))).toEqual([])
    }
    expect(notes).toEqual([
      expect.stringContaining('Layanan berbayar, terbuka untuk siapa pun: bulan pertama gratis'),
      expect.stringContaining('A paid service, open to anyone: the first month is free'),
      expect.stringContaining('誰でも使える有料のサービスです。最初の1か月は無料で'),
    ])
  })

  it('says in every language what happens to an unpaid account, and that a fingerprint stays', () => {
    const [id, en, ja] = [agreementId, agreementEn, agreementJa].map((words) => words.agreement.summary)
    expect(id?.about.note).toContain('dihapus setelah 30 hari')
    expect(en?.about.note).toContain('deleted after 30 days')
    expect(ja?.about.note).toContain('30日後に削除')
    expect(id?.howLong.note).toContain('bulan gratis hanya bisa dipakai sekali')
    expect(en?.howLong.note).toContain('the free month can only be used once')
    expect(ja?.howLong.note).toContain('無料の1か月を一度しか使えない')
  })

  it('keeps the full text a tap away', async () => {
    const view = await screen(true, 11)
    await view.get('[data-test=full-text]').trigger('click')
    expect(view.get('[data-test=agreement-text]').text()).toContain('Photos never go to a model.')
  })

  it('shows only the full text for another version, which the parts do not read', async () => {
    const view = await screen(true, 10)
    expect(view.find('[data-test=agreement-summary]').exists()).toBe(false)
    expect(view.find('[data-test=full-text]').exists()).toBe(false)
  })
})
