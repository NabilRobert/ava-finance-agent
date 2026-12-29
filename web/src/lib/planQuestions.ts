// How plan messages were answered (D150, from D147's counts), as /api/admin/activity returns it
// (src/ava/api/activity_models.py: PlanQuestionsResponse). Whole days on the admin's clock,
// with no person or chat, so Ava sends null when either filter is on. This file only does the
// sums the line shows: "menu" counts the menu being shown, so it is a sum of its own and not a
// topic row.
export const MENU_TOPIC = 'menu'
export const UNREAD_TOPIC = 'unread' // a plan word the reader couldn't read: it went to the AI

export interface PlanTopicCount {
  topic: string // a plan topic, "menu" or "unread"; topics grow with Ava's word files
  answered: number
  picked: number
  to_model: number
}

export interface PlanQuestions {
  since_day: string // the first whole day counted, ISO
  topics: PlanTopicCount[] // most first
}

export interface PlanSums {
  answered: number
  picked: number
  toModel: number
  menuShown: number
}

export function planSums(plans: PlanQuestions): PlanSums {
  const sums: PlanSums = { answered: 0, picked: 0, toModel: 0, menuShown: 0 }
  for (const row of plans.topics) {
    if (row.topic === MENU_TOPIC) {
      sums.menuShown += row.answered
      continue
    }
    sums.answered += row.answered
    sums.picked += row.picked
    sums.toModel += row.to_model
  }
  return sums
}

// The rows under the sums: every topic but the menu.
export function topicRows(plans: PlanQuestions): PlanTopicCount[] {
  return plans.topics.filter((row) => row.topic !== MENU_TOPIC)
}
