// How plan messages were answered, on Yosan at work (D150): the sums, the menu kept out of the
// topics, the line under the AI share, and nothing when a person or a chat is picked. Every
// count here is made up.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { AI_GROUPS, type AiShare } from '@/lib/aiShare'
import { planSums, topicRows, type PlanQuestions } from '@/lib/planQuestions'
import AiShareCard from '@/components/admin/AiShareCard.vue'

const PLANS: PlanQuestions = {
  since_day: '2026-12-22',
  topics: [
    { topic: 'price', answered: 3, picked: 1, to_model: 0 },
    { topic: 'menu', answered: 2, picked: 0, to_model: 0 },
    { topic: 'unread', answered: 0, picked: 0, to_model: 1 },
  ],
}

function shareWith(plans: PlanQuestions | null): AiShare {
  const groups = AI_GROUPS.map((group) => ({ group, count: 0, in_share: true }))
  return { groups, drafts: 0, drafts_with_ai: 0, plan_questions: plans }
}

describe('plan questions', () => {
  it('sums the outcomes and counts the menu on its own', () => {
    expect(planSums(PLANS)).toEqual({ answered: 3, picked: 1, toModel: 1, menuShown: 2 })
    expect(topicRows(PLANS).map((row) => row.topic)).toEqual(['price', 'unread'])
  })

  it('shows its own line under the share, with each topic', () => {
    const card = mount(AiShareCard, { props: { share: shareWith(PLANS) } })
    const line = card.get('[data-test=plan-questions]')
    expect(line.text()).toContain('Plan questions since Tuesday 22 December')
    expect(line.get('[data-test=plan-sums]').text()).toBe(
      '3 answered at once · 1 picked from the menu · 1 went to the AI',
    )
    expect(line.text()).toContain('Menu shown 2 times')
    expect(line.get('[data-test=plan-topic-unread]').text()).toContain('Not read')
    expect(line.find('[data-test=plan-topic-menu]').exists()).toBe(false)
  })

  it('says none were asked in days without a plan question', () => {
    const card = mount(AiShareCard, { props: { share: shareWith({ since_day: '2026-12-22', topics: [] }) } })
    expect(card.get('[data-test=plan-none]').text()).toBe('No plan questions in these days.')
  })

  it('is left out when a person or a chat is picked', () => {
    const card = mount(AiShareCard, { props: { share: shareWith(null) } })
    expect(card.find('[data-test=plan-questions]').exists()).toBe(false)
  })
})
