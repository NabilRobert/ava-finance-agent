// Paket's contact number card (D153): asked with WhatsApp's number only offered, a bad number
// explained, changed at any time, removed after a question and only when Ava allows it. Every
// number is made up.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ContactNumberCard from '@/components/plan/ContactNumberCard.vue'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import { showsContactNumber } from '@/lib/plan'
import { planToday, requestIn, viewWith } from './planFixtures'

const NUMBER = '+6281200000001'
const FROM_WHATSAPP = '+6281200000002'
const CONFLICT = 409
interface CardProps {
  number: string | null
  suggestion: string | null
  canRemove: boolean
  waitingFor: string | null
  isFrozen: boolean
}
const GIVEN: CardProps = { number: NUMBER, suggestion: null, canRemove: true, waitingFor: null, isFrozen: false }
const ASKED: CardProps = { ...GIVEN, number: null, canRemove: false }

const card = (props: Partial<CardProps>) =>
  mount(ContactNumberCard, { props: { ...GIVEN, ...props }, attachTo: document.body })

afterEach(() => vi.restoreAllMocks())

describe('asking for a number', () => {
  it("offers WhatsApp's number and saves nothing until the person does", async () => {
    const save = vi.spyOn(api, 'putJson').mockResolvedValue({ number: FROM_WHATSAPP, problem: null })
    const asked = card({ ...ASKED, suggestion: FROM_WHATSAPP })
    const input = asked.get('input').element
    expect(input.value).toBe('')
    await asked.get('[data-test=contact-number-suggestion]').trigger('click')
    expect(input.value).toBe(FROM_WHATSAPP)
    expect(save).not.toHaveBeenCalled()
    await asked.get('form').trigger('submit')
    await flushPromises()
    expect(save).toHaveBeenCalledWith('/api/plan/contact-number', { number: FROM_WHATSAPP })
    expect(asked.emitted('changed')).toHaveLength(1)
  })

  it.each([
    ['not_a_number', 'Type digits only'],
    ['too_short', 'too short'],
    ['too_long', 'too long'],
    ['no_country', 'Start the number with 0'],
  ])('says what is wrong with a bad number (%s) and keeps what was typed', async (problem, words) => {
    vi.spyOn(api, 'putJson').mockResolvedValue({ number: null, problem })
    const asked = card(ASKED)
    await asked.get('input').setValue('812')
    await asked.get('form').trigger('submit')
    await flushPromises()
    expect(asked.get('[data-test=contact-number-problem]').text()).toContain(words)
    expect(asked.get('input').element.value).toBe('812')
    expect(asked.emitted('changed')).toBeUndefined()
  })

  it('says Yosan is away when it is, and can be tried again', async () => {
    vi.spyOn(api, 'putJson').mockRejectedValue(new TypeError('offline'))
    const asked = card(ASKED)
    await asked.get('input').setValue(NUMBER)
    await asked.get('form').trigger('submit')
    await flushPromises()
    expect(asked.find('[role=alert]').exists()).toBe(true)
    expect(asked.get('[data-test=contact-number-save]').attributes('disabled')).toBeUndefined()
  })
})

describe('a number that was given', () => {
  it('is shown, and Ubah can be left without changing it', async () => {
    const given = card({})
    expect(given.get('[data-test=contact-number-shown]').text()).toBe(NUMBER)
    await given.get('[data-test=contact-number-change]').trigger('click')
    expect(given.get('input').element.value).toBe(NUMBER)
    await given.get('[data-test=contact-number-keep]').trigger('click')
    expect(given.find('input').exists()).toBe(false)
    expect(given.emitted('changed')).toBeUndefined()
  })

  it('is removed only after a question', async () => {
    const remove = vi.spyOn(api, 'deleteJson').mockResolvedValue({ number: null, problem: null })
    const given = card({})
    await given.get('[data-test=contact-number-remove]').trigger('click')
    expect(remove).not.toHaveBeenCalled()
    await given.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(remove).toHaveBeenCalledWith('/api/plan/contact-number')
    expect(given.emitted('changed')).toHaveLength(1)
  })

  it('has no Hapus while a paid plan needs it, and says when it comes', () => {
    const given = card({ canRemove: false })
    expect(given.find('[data-test=contact-number-remove]').exists()).toBe(false)
    expect(given.text()).toContain('You can remove it once your paid plan is over.')
    expect(given.find('[data-test=contact-number-change]').exists()).toBe(true)
  })

  it('stays, with the reason, when a plan began elsewhere', async () => {
    vi.spyOn(api, 'deleteJson').mockRejectedValue(new ApiError(CONFLICT, 'still_paying'))
    const given = card({})
    await given.get('[data-test=contact-number-remove]').trigger('click')
    await given.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(given.text()).toContain('You can remove it once your paid plan is over.')
    expect(given.emitted('changed')).toBeUndefined()
  })

  it('cannot be changed by someone frozen', () => {
    expect(card({ isFrozen: true }).find('[data-test=contact-number-change]').exists()).toBe(false)
  })
})

describe('when the card is there', () => {
  const NONE = { contact_number: null }
  const GRATIS = planToday('gratis', null)

  it('asks someone whose request is from before it was asked, beside that request', () => {
    expect(showsContactNumber(viewWith(requestIn('proof_sent'), NONE), 'proof_sent', GRATIS)).toBe(true)
  })

  it.each(['paid', 'grace'] as const)('asks someone who paid before it was asked (%s)', (reason) => {
    expect(showsContactNumber(viewWith(null, NONE), 'choose', planToday(reason, '2027-02-03'))).toBe(true)
  })

  it.each(['gratis', 'free_month'] as const)('asks nobody who is only looking (%s)', (reason) => {
    expect(showsContactNumber(viewWith(null, NONE), 'choose', planToday(reason, null))).toBe(false)
  })

  it('asks nobody who is frozen, and keeps a given number in sight', () => {
    expect(showsContactNumber(viewWith(requestIn('proof_sent'), NONE), 'frozen', GRATIS)).toBe(false)
    expect(showsContactNumber(viewWith(null), 'choose', GRATIS)).toBe(true)
  })
})
