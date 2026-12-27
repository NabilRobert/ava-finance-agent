// "What's new": shown once per browser after an update, any time from its link, and the
// same reusable pop-up for whichever release it's given.
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it } from 'vitest'
import { Sparkles } from 'lucide-vue-next'
import { LATEST, closeWhatsNew, openWhatsNew, showIfNew, whatsNew } from '@/lib/whatsNew'
import WhatsNew from '@/components/ui/WhatsNew.vue'

beforeEach(() => {
  window.localStorage.clear()
  whatsNew.isOpen = false
  document.body.innerHTML = ''
})

describe('when what’s new opens', () => {
  it('opens once after an update, then not again in this browser', () => {
    showIfNew()
    expect(whatsNew.isOpen).toBe(true)
    closeWhatsNew()
    showIfNew()
    expect(whatsNew.isOpen).toBe(false)
  })

  it('opens from its link even after it was shown', () => {
    showIfNew()
    closeWhatsNew()
    openWhatsNew()
    expect(whatsNew.isOpen).toBe(true)
  })
})

describe('the pop-up', () => {
  it("lists each of the newest release's changes, with a title and a line", () => {
    mount(WhatsNew, { props: { release: LATEST }, attachTo: document.body })
    const changes = document.querySelectorAll('[data-test=whats-new-change]')
    expect(changes).toHaveLength(LATEST.changes.length)
    expect(document.body.textContent).toContain('Terms, version 10')
  })

  it('dates a second release of the day from its id', () => {
    const release = { id: '2026-12-08-2', changes: [{ key: 'ranges', icon: Sparkles }] }
    mount(WhatsNew, { props: { release }, attachTo: document.body })
    expect(document.body.textContent).toContain('Wawasan for any span')
    expect(document.body.textContent).toContain('2026')
    expect(document.body.textContent).not.toContain('Invalid Date')
  })

  it('shows whichever release it is given', () => {
    const release = { id: '2026-12-08', changes: [{ key: 'theme', icon: Sparkles }] }
    mount(WhatsNew, { props: { release }, attachTo: document.body })
    expect(document.querySelectorAll('[data-test=whats-new-change]')).toHaveLength(1)
  })

  it('closes with its button', async () => {
    const popup = mount(WhatsNew, { props: { release: LATEST }, attachTo: document.body })
    ;(document.querySelector('[data-test=whats-new-close]') as HTMLButtonElement).click()
    expect(popup.emitted('close')).toHaveLength(1)
  })
})
