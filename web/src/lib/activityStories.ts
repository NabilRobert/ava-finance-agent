// Proses Yosan's stories: a request with the save that kept its draft, as one, and each
// story's outcome in plain words. A save whose draft is listed joins that draft's story; a
// save on its own (its draft outside the window, or one from before saves were linked)
// stays a story of its own.
import type { ActivityRequest, EntryShape } from './activity'

export interface Story {
  request: ActivityRequest
  save: ActivityRequest | null // the request that saved this draft, when listed
}

export function buildStories(requests: ActivityRequest[]): Story[] {
  const byId = new Map(requests.map((request) => [request.request_id, request]))
  const joined = new Set<string>()
  const stories: Story[] = []
  for (const request of requests) {
    const saveId = request.details?.confirm_request_id
    const save = saveId ? (byId.get(saveId) ?? null) : null
    if (save) joined.add(save.request_id)
    stories.push({ request, save })
  }
  return stories.filter((story) => !joined.has(story.request.request_id))
}

// What a story came to: an i18n key under activity.outcomes, and what it names.
export interface Outcome {
  key: string
  detail?: string // the refusal's reason, or the step that failed and its error
}

function failedStep(request: ActivityRequest): string | undefined {
  const step = request.steps.find((candidate) => candidate.status === 'failed')
  if (!step) return undefined
  return step.error_type ? `${step.step_kind} (${step.error_type})` : step.step_kind
}

// A request that didn't finish well says so, whatever its kind.
function unfinished(request: ActivityRequest): Outcome | null {
  if (request.status === 'refused') return { key: 'refused', detail: request.refusal_reason ?? undefined }
  if (request.status === 'failed') return { key: 'failed', detail: failedStep(request) }
  if (request.status === 'running') return { key: 'running' }
  return null
}

function finished(story: Story): Outcome {
  const { request, save } = story
  if (request.kind === 'ask') return { key: 'answered' }
  if (request.kind === 'attach') return { key: 'attached' }
  const isSaved = request.kind === 'confirm' || save !== null || request.details?.outcome === 'saved'
  if (isSaved) return { key: 'saved' }
  // Without the details (someone not on agreement v3) a draft's fate is unknown: its save,
  // if any, is a story of its own.
  if (!request.details) return { key: 'read' }
  return { key: request.details.outcome === 'discarded' ? 'notSaved' : 'drafted' }
}

// The save decides a draft's story when there is one; otherwise the request itself does.
export function outcomeOf(story: Story): Outcome {
  return unfinished(story.save ?? story.request) ?? finished(story)
}

// What the person changed between Yosan's reading and the saved entry, field by field:
// "category: Makan → Hiburan". The entry is as it is now, so a later edit shows here too.
const COMPARED: (keyof EntryShape)[] = ['transaction_name', 'amount_minor', 'category', 'occurred_on', 'occurred_time']

export function changesBetween(read: EntryShape | undefined, entry: EntryShape | undefined): string[] {
  if (!read || !entry) return []
  const changes: string[] = []
  for (const field of COMPARED) {
    const before = read[field]
    const after = entry[field]
    if (before != null && after != null && String(before) !== String(after)) {
      changes.push(`${field}: ${String(before)} → ${String(after)}`)
    }
  }
  return changes
}
