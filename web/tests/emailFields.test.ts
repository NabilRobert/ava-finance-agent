// The email boards' fields (EmailField, PasswordField) and Cloudflare's check (TurnstileBox):
// the right keyboard and autofill, the eye that shows a password, and a token for one send.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import EmailField from '@/components/ui/EmailField.vue'
import PasswordField from '@/components/ui/PasswordField.vue'
import TurnstileBox from '@/components/ui/TurnstileBox.vue'
import type { TurnstileApi, TurnstileOptions } from '@/lib/turnstile'

describe('an email field', () => {
  it('asks for an email keyboard and the address the browser knows', () => {
    const field = mount(EmailField, { props: { modelValue: '', label: 'Email' } })
    const box = field.get('input')
    expect(box.attributes('type')).toBe('email')
    expect(box.attributes('autocomplete')).toBe('email')
    expect(field.get('label').attributes('for')).toBe(box.attributes('id'))
  })

  it('shows why an address was refused, tied to the box', () => {
    const field = mount(EmailField, { props: { modelValue: 'x', label: 'Email', error: 'Check it' } })
    const box = field.get('input')
    expect(box.attributes('aria-invalid')).toBe('true')
    expect(field.get(`#${box.attributes('aria-describedby')}`).text()).toBe('Check it')
  })
})

describe('a password field', () => {
  it('hides the password until the eye is pressed', async () => {
    const field = mount(PasswordField, { props: { modelValue: 'secret', label: 'Password' } })
    const eye = field.get('button')
    expect(field.get('input').attributes('type')).toBe('password')
    expect(eye.attributes('aria-pressed')).toBe('false')
    await eye.trigger('click')
    expect(field.get('input').attributes('type')).toBe('text')
    expect(eye.attributes('aria-pressed')).toBe('true')
  })

  it('fills the saved password, or offers a new one when it is new', () => {
    const saved = mount(PasswordField, { props: { modelValue: '', label: 'Password' } })
    const fresh = mount(PasswordField, { props: { modelValue: '', label: 'New', isNew: true } })
    expect(saved.get('input').attributes('autocomplete')).toBe('current-password')
    expect(fresh.get('input').attributes('autocomplete')).toBe('new-password')
  })

  it('shows the hint, and the refusal in its place', () => {
    const hinted = mount(PasswordField, { props: { modelValue: '', label: 'P', hint: 'At least 10' } })
    const refused = mount(PasswordField, {
      props: { modelValue: '', label: 'P', hint: 'At least 10', error: 'Too short' },
    })
    expect(hinted.text()).toContain('At least 10')
    expect(refused.text()).toContain('Too short')
    expect(refused.text()).not.toContain('At least 10')
  })
})

describe("Cloudflare's check", () => {
  afterEach(() => {
    delete window.turnstile
  })

  function fakeTurnstile(): { api: TurnstileApi; options: () => TurnstileOptions } {
    let seen: TurnstileOptions | null = null
    const api: TurnstileApi = {
      render: vi.fn((_element, options) => {
        seen = options
        return 'widget-1'
      }),
      reset: vi.fn(),
      remove: vi.fn(),
    }
    window.turnstile = api
    return { api, options: () => seen as unknown as TurnstileOptions }
  }

  it("hands on Cloudflare's token, and forgets it when it expires", async () => {
    const { options } = fakeTurnstile()
    const box = mount(TurnstileBox, { props: { siteKey: '1x00000000000000000000AA' } })
    await flushPromises()
    expect(options().sitekey).toBe('1x00000000000000000000AA')
    options().callback('token-1')
    options()['expired-callback']()
    expect(box.emitted('token')).toEqual([['token-1'], [null]])
  })

  it('asks Cloudflare for a fresh token after each send', async () => {
    const { api } = fakeTurnstile()
    const box = mount(TurnstileBox, { props: { siteKey: 'key' } })
    await flushPromises()
    ;(box.vm as unknown as { reset: () => void }).reset()
    expect(api.reset).toHaveBeenCalledWith('widget-1')
    expect(box.emitted('token')).toEqual([[null]])
  })

  it('says when the check failed, so the page can tell the person', async () => {
    const { options } = fakeTurnstile()
    const box = mount(TurnstileBox, { props: { siteKey: 'key' } })
    await flushPromises()
    options()['error-callback']()
    expect(box.emitted('failed')).toHaveLength(1)
  })

  it('takes its widget away when the form closes', async () => {
    const { api } = fakeTurnstile()
    const box = mount(TurnstileBox, { props: { siteKey: 'key' } })
    await flushPromises()
    box.unmount()
    expect(api.remove).toHaveBeenCalledWith('widget-1')
  })
})
