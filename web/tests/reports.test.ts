// "Report / Suggest" and the admin's inbox (D98): the form sends the kind, the text and the
// page, counts to 2,000 and says Yosan's refusals in words; the inbox counts the new ones,
// offers only the replies that fit, the admin's own words last (D159), says where the person
// reads it, and saves a status, a note or a reply, then loads again, or says on the card why
// not; a sign-in code report (D97) is approved or rejected only with a reason; and Reports
// shows in the navigation only while REPORTS_ON is on.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import { MORE, SIDEBAR, listedFor } from '@/lib/pages'
import { MAX_REPORT_CHARS, type Inbox, type InboxReport } from '@/lib/reports'
import ReportCard from '@/components/reports/ReportCard.vue'
import ReportDialog from '@/components/reports/ReportDialog.vue'
import ReportsPage from '@/pages/ReportsPage.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
  patchJson: vi.fn(),
}))

beforeEach(() => {
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

const REPORT: InboxReport = {
  report_id: 'r1',
  reference: '3F2A6C',
  user_id: 'u1',
  kind: 'bug',
  text: 'The summary chart is blank',
  channel: 'web',
  page: '/insights',
  app_version: 'dev',
  sent_at: '2026-12-22T09:00:00Z',
  status: 'new',
  closed_at: null,
  note: null,
  reply: null,
  replied_at: null,
  reason: null,
  told_on: 'telegram',
  replies: ['fixed', 'already_known', 'works_as_intended', 'need_detail', 'custom'],
  reasoned_replies: ['custom'],
}

const CODE_REPORT: InboxReport = {
  ...REPORT,
  report_id: 'c1',
  reference: 'K7Q2MX',
  kind: 'code',
  text: "I wasn't signing in",
  channel: 'email',
  page: null,
  replies: ['approved', 'rejected'],
  reasoned_replies: ['approved', 'rejected'],
}

function dialog() {
  return mount(ReportDialog, { props: { page: '/insights' }, attachTo: document.body })
}

function body(): HTMLElement {
  return document.body
}

async function write(text: string): Promise<void> {
  const area = body().querySelector<HTMLTextAreaElement>('[data-test="report-text"]')!
  area.value = text
  area.dispatchEvent(new Event('input'))
  await flushPromises()
}

describe('the report form', () => {
  it('sends the kind, the text and the page, then thanks them', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ report_id: 'r1' })
    dialog()
    await write('  The chart is blank  ')
    body().querySelector<HTMLButtonElement>('[data-test="report-send"]')!.click()
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/reports', {
      kind: 'bug',
      text: 'The chart is blank',
      page: '/insights',
    })
    expect(body().querySelector('[data-test="report-sent"]')?.textContent).toBe('Thanks, we got it.')
  })

  it('refuses to send past 2,000 characters and says so', async () => {
    dialog()
    await write('a'.repeat(MAX_REPORT_CHARS + 1))
    expect(body().querySelector<HTMLButtonElement>('[data-test="report-send"]')!.disabled).toBe(true)
    expect(body().querySelector('[data-test="report-count"]')?.textContent).toContain('Keep it to 2000')
  })

  it('says a card number was refused, in words', async () => {
    vi.mocked(api.postJson).mockRejectedValue(new ApiError(422, 'sensitive_number'))
    dialog()
    await write('card 4111 1111 1111 1111')
    body().querySelector<HTMLButtonElement>('[data-test="report-send"]')!.click()
    await flushPromises()
    expect(body().querySelector('[role="alert"]')?.textContent).toContain('card or account number')
    expect(body().querySelector('[data-test="report-sent"]')).toBeNull()
  })

  it("says the day's limit is reached", async () => {
    vi.mocked(api.postJson).mockRejectedValue(new ApiError(429, 'daily_limit'))
    dialog()
    await write('one more')
    body().querySelector<HTMLButtonElement>('[data-test="report-send"]')!.click()
    await flushPromises()
    expect(body().querySelector('[role="alert"]')?.textContent).toContain("You've sent 5 today")
  })
})

describe('a report in the inbox', () => {
  it('offers only the replies that fit, in full, and emits the one picked', async () => {
    const card = mount(ReportCard, { props: { report: REPORT, isBusy: false } })
    const options = card.findAll('input[type="radio"]')
    expect(options).toHaveLength(REPORT.replies.length)
    expect(card.text()).toContain('Fixed: the problem you reported is fixed.')
    await options[0]!.setValue(true)
    await card.find('[data-test="send-reply"]').trigger('click')
    expect(card.emitted('reply')).toEqual([[{ reply: 'fixed' }]])
    expect(card.find('[data-test="report-reason-field"]').exists()).toBe(false)
  })

  it("sends the admin's own words as typed, and nothing while the box is blank", async () => {
    const card = mount(ReportCard, { props: { report: REPORT, isBusy: false } })
    const own = card.findAll('input[type="radio"]').at(-1)!
    await own.setValue(true)
    const send = card.find('[data-test="send-reply"]')
    await card.find('[data-test="report-reason-field"]').setValue('  \n ')
    expect(card.find('[data-test="own-reply-empty"]').text()).toBe('Write something first, then send it.')
    expect(send.attributes('disabled')).toBeDefined()
    await card.find('[data-test="report-reason-field"]').setValue('Hi!\nTry it again now. ')
    expect(card.find('[data-test="own-reply-empty"]').exists()).toBe(false)
    await send.trigger('click')
    expect(card.emitted('reply')).toEqual([[{ reply: 'custom', reason: 'Hi!\nTry it again now.' }]])
  })

  it("shows the admin's own words once sent, with no reason before them", () => {
    const answered = { ...REPORT, reply: 'custom' as const, reason: 'Hi!\nTry again.', status: 'done' as const }
    const card = mount(ReportCard, { props: { report: answered, isBusy: false } })
    expect(card.find('[data-test="report-reason"]').element.textContent).toBe('Hi!\nTry again.')
    expect(card.find('[data-test="report-reply"]').text()).not.toContain('Reason:')
  })

  it.each([
    ['telegram', 'They read it on Telegram.'],
    ['whatsapp', 'They read it with their next WhatsApp message.'],
    [null, 'They have no chat connected, so a reply reaches no one.'],
  ] as const)('says where the person reads the reply (%s)', (toldOn, line) => {
    const card = mount(ReportCard, { props: { report: { ...REPORT, told_on: toldOn }, isBusy: false } })
    expect(card.find('[data-test="told-on"]').text()).toBe(line)
  })

  it("sends a code report's decision only with a reason, trimmed", async () => {
    const card = mount(ReportCard, { props: { report: CODE_REPORT, isBusy: false } })
    await card.findAll('input[type="radio"]')[1]!.setValue(true)
    const send = card.find('[data-test="send-reply"]')
    expect(send.attributes('disabled')).toBeDefined()
    await card.find('[data-test="report-reason-field"]').setValue('  Many addresses from one place  ')
    await send.trigger('click')
    expect(card.emitted('reply')).toEqual([[{ reply: 'rejected', reason: 'Many addresses from one place' }]])
  })

  it('leads with its reference, and shows the reason once decided', () => {
    const open = mount(ReportCard, { props: { report: CODE_REPORT, isBusy: false } })
    expect(open.find('[data-test="report-reference"]').text()).toBe('#K7Q2MX')
    const decided = { ...CODE_REPORT, reply: 'approved' as const, reason: 'Clearly not you', status: 'done' as const }
    const card = mount(ReportCard, { props: { report: decided, isBusy: false } })
    expect(card.find('[data-test="report-reason"]').text()).toBe('Reason: Clearly not you')
  })

  it('names the page it came from as the navigation does', () => {
    const card = mount(ReportCard, { props: { report: REPORT, isBusy: false } })
    expect(card.text()).toContain('on Insights')
    const unknown = mount(ReportCard, { props: { report: { ...REPORT, page: '/old' }, isBusy: false } })
    expect(unknown.text()).toContain('on /old')
  })

  it('shows the reply once answered, with no picker', () => {
    const answered = { ...REPORT, reply: 'fixed' as const, replied_at: '2026-12-22T10:00:00Z', status: 'done' as const }
    const card = mount(ReportCard, { props: { report: answered, isBusy: false } })
    expect(card.find('[data-test="report-reply"]').text()).toContain('Fixed:')
    expect(card.find('[data-test="send-reply"]').exists()).toBe(false)
  })

  it('emits a status change, and a changed note only when saved', async () => {
    const card = mount(ReportCard, { props: { report: REPORT, isBusy: false } })
    await card.find('[role="radio"][aria-checked="false"]').trigger('click')
    expect(card.emitted('change')).toEqual([[{ status: 'seen' }]])
    expect(card.find('[data-test="save-note"]').exists()).toBe(false)
    await card.find('[data-test="report-note"]').setValue(' check the query ')
    await card.find('[data-test="save-note"]').trigger('click')
    expect(card.emitted('change')?.[1]).toEqual([{ note: 'check the query' }])
  })

  it('takes a note saved elsewhere when its report changes', async () => {
    const card = mount(ReportCard, { props: { report: REPORT, isBusy: false } })
    await card.setProps({ report: { ...REPORT, note: 'from the server' } })
    expect((card.find('[data-test="report-note"]').element as HTMLTextAreaElement).value).toBe('from the server')
  })
})

describe('the inbox page', () => {
  const INBOX: Inbox = { reports: [REPORT], new_count: 1 }

  it('counts the new ones and loads again after a reply', async () => {
    vi.mocked(api.getJson).mockResolvedValue(INBOX)
    vi.mocked(api.postJson).mockResolvedValue({})
    const page = mount(ReportsPage)
    await flushPromises()
    expect(page.find('[data-test="new-count"]').text()).toBe('1 new')
    await page.find('input[type="radio"]').setValue(true)
    await page.find('[data-test="send-reply"]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/admin/reports/r1/reply', { reply: 'fixed' })
    expect(api.getJson).toHaveBeenCalledTimes(2)
  })

  it.each([
    ['sensitive_number', "That looks like a card or account number, so it wasn't sent."],
    ['already_answered', 'This one is already answered. Load the page again to see the reply.'],
  ])('says %s on the card it was about, and keeps what was typed', async (reason, line) => {
    vi.mocked(api.getJson).mockResolvedValue({ reports: [{ ...REPORT, report_id: 'r2' }, REPORT], new_count: 2 })
    vi.mocked(api.postJson).mockRejectedValue(new ApiError(422, reason))
    const page = mount(ReportsPage)
    await flushPromises()
    const [other, card] = page.findAllComponents(ReportCard)
    await card!.findAll('input[type="radio"]').at(-1)!.setValue(true)
    await card!.find('[data-test="report-reason-field"]').setValue('4111 1111 1111 1111')
    await card!.find('[data-test="send-reply"]').trigger('click')
    await flushPromises()
    expect(card!.find('[role="alert"]').text()).toBe(line)
    expect((card!.find('[data-test="report-reason-field"]').element as HTMLTextAreaElement).value).toContain('4111')
    expect(other!.find('[role="alert"]').exists()).toBe(false)
    expect(api.getJson).toHaveBeenCalledTimes(1)
  })

  it('asks Yosan again when a filter changes', async () => {
    vi.mocked(api.getJson).mockResolvedValue(INBOX)
    const page = mount(ReportsPage)
    await flushPromises()
    const [kindFilter] = page.findAll('[role="radiogroup"]')
    await kindFilter!.findAll('[role="radio"]')[2]!.trigger('click')
    await flushPromises()
    expect(api.getJson).toHaveBeenLastCalledWith('/api/admin/reports', { kind: 'idea', status: '', reference: '' })
  })

  it('finds a report by the reference a person quotes, once Enter is pressed', async () => {
    vi.mocked(api.getJson).mockResolvedValue(INBOX)
    const page = mount(ReportsPage)
    await flushPromises()
    await page.find('[data-test="reference-filter"]').setValue(' #3f2a6c ')
    await flushPromises()
    expect(api.getJson).toHaveBeenLastCalledWith('/api/admin/reports', {
      kind: '',
      status: '',
      reference: '#3f2a6c',
    })
  })
})

describe('the navigation', () => {
  const ADMIN = { isApproved: true, isAdmin: true }

  it('lists Reports for the admin only while reports are on', () => {
    const names = (hasReports: boolean) => listedFor({ ...ADMIN, hasReports }, SIDEBAR).map((page) => page.name)
    expect(names(true)).toContain('reports')
    expect(names(false)).not.toContain('reports')
    expect(listedFor({ isApproved: true, isAdmin: false, hasReports: true }, MORE).map((p) => p.name)).not.toContain(
      'reports',
    )
  })
})
