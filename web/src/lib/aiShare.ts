// How many questions needed the AI, and which (D150), as /api/admin/activity returns it
// (src/ava/api/activity_models.py: AiShareResponse). Ava decides each question's group and
// which groups count (src/ava/activity/ai_groups.py); this file only does the sums the card
// shows, so the card and its tests read one rule. Percents follow shares.ts: only nothing
// reads 0%, only all reads 100%, and a part under 1% reads "<1%", so one AI answer in 300 never
// shows as "100% without AI". The groups' parts may then not add up to exactly 100.
import type { PlanQuestions } from './planQuestions'
import { ratioPercent, type ShownPercent } from './shares'

export const AI_GROUPS = ['ai', 'plain', 'fixed', 'small_talk', 'refused', 'cache', 'unknown'] as const
export type AiGroup = (typeof AI_GROUPS)[number]

export interface AiGroupCount {
  group: AiGroup
  count: number
  in_share: boolean // small talk and unknown are shown but left out of the share
}

export interface AiShare {
  groups: AiGroupCount[] // every group, zeros included
  drafts: number
  drafts_with_ai: number // drafts whose category a model was asked for
  plan_questions: PlanQuestions | null // null: a person or a chat is picked (planQuestions.ts)
}

export interface ShareSums {
  questions: number // the questions the share counts
  withAi: number
  withoutAiPercent: ShownPercent | null // null: no question counted, so no share to show
}

export function shareSums(share: AiShare): ShareSums {
  let questions = 0
  let withAi = 0
  for (const row of share.groups) {
    if (!row.in_share) continue
    questions += row.count
    if (row.group === 'ai') withAi += row.count
  }
  return { questions, withAi, withoutAiPercent: percentWithoutAi(questions, withAi) }
}

// The part of `total` done without the AI; null when there was none.
export function percentWithoutAi(total: number, withAi: number): ShownPercent | null {
  return ratioPercent(total - withAi, total)
}

// A counted group's part of the counted questions; null when none was counted.
export function groupPercent(row: AiGroupCount, questions: number): ShownPercent | null {
  return ratioPercent(row.count, questions)
}
