// The Paket page's state and actions (D135): it reads the plan (S1) and the request (part P)
// together, and after each action reads the request again, so the page always shows what Ava
// holds. One action runs at a time; its failure is said in the person's words, beside the
// step it came from. A refusal that means the page was behind (already open, no longer open,
// already approved) reads the request again too, so the next step is the right one.
import { ref } from 'vue'
import { i18n } from '@/i18n'
import { ApiError } from './api'
import { useBusyAction } from './busyAction'
import { failureMessage } from './failure'
import { ownPlan } from './ownPlan'
import {
  activateNow,
  cancelRequest,
  readPlan,
  readPlanRequest,
  sendProof,
  startRequest,
  type PlanRequestView,
  type PlanSummary,
} from './plan'

export type PlanAction = 'sign-up' | 'proof' | 'activate' | 'cancel'
export type PlanDone = 'proof' | 'activated' | 'cancelled' | null

const PLAN_REFUSALS = [
  'needs_email',
  'needs_username',
  'needs_contact_number',
  'already_open',
  'payment_unavailable',
  'no_open_request',
  'already_approved',
  'too_many_files',
  'rate_limited',
]
const BEHIND_REFUSALS = ['already_open', 'no_open_request', 'already_approved', 'needs_contact_number']
const NOT_FOUND = 404 // Ava's person routes while plans are off for everyone

function reasonOf(error: unknown): string {
  return error instanceof ApiError ? error.reason : ''
}

// rate_limited is a daily limit for proofs (bug 175) and sign-ups (bug 179), so those say
// "tomorrow"; for typed codes it stays "later".
const DAILY_LIMIT_WORDS: Partial<Record<PlanAction, string>> = {
  proof: 'plan.refusals.proofsToday',
  'sign-up': 'plan.refusals.signUpsToday',
}

// Ava's refusals by name; a proof's file refusals as receipts word them; anything else as usual.
export function planFailureMessage(error: unknown, action: PlanAction): string {
  const reason = reasonOf(error)
  const daily = DAILY_LIMIT_WORDS[action]
  if (reason === 'rate_limited' && daily) return i18n.global.t(daily)
  if (PLAN_REFUSALS.includes(reason)) return i18n.global.t(`plan.refusals.${reason}`)
  return action === 'proof' ? failureMessage(error, 'attach.refusedNote') : failureMessage(error)
}

// What the page shows: the plan and the request, read together.
function usePlanData() {
  const summary = ref<PlanSummary | null>(null)
  const view = ref<PlanRequestView | null>(null)
  const hasFailed = ref(false)
  const isOff = ref(false) // Ava says plans are off: the page goes home

  async function load(): Promise<void> {
    hasFailed.value = false
    try {
      ;[summary.value, view.value] = await Promise.all([readPlan(), readPlanRequest()])
      ownPlan.today = summary.value // the shell's banner follows what this page reads
    } catch (error) {
      isOff.value = error instanceof ApiError && error.status === NOT_FOUND
      hasFailed.value = !isOff.value
    }
  }

  return { summary, view, hasFailed, isOff, load }
}

// One action behind the page's buttons, then the request read again (also after a refusal
// that means the page was behind). True when it worked.
function useOneAction(load: () => Promise<void>) {
  const lastAction = ref<PlanAction | null>(null)
  const { isBusy, problem, run } = useBusyAction((error) => planFailureMessage(error, lastAction.value ?? 'sign-up'))

  async function act(action: PlanAction, work: () => Promise<unknown>): Promise<boolean> {
    lastAction.value = action
    let refusal = ''
    const reasonKept = async (): Promise<void> => {
      await work().catch((error: unknown) => {
        refusal = reasonOf(error)
        throw error
      })
    }
    const isDone = await run(reasonKept)
    if (isDone || BEHIND_REFUSALS.includes(refusal)) await load()
    return isDone
  }

  // The failure to show beside one step's control, and only that one.
  const problemFor = (action: PlanAction): string => (lastAction.value === action ? problem.value : '')

  return { isBusy, act, problemFor }
}

export function usePlanPage() {
  const data = usePlanData()
  const { isBusy, act, problemFor } = useOneAction(data.load)
  const done = ref<PlanDone>(null)
  const unsentProof = ref<File | null>(null) // kept after a failed send, for "Kirim lagi"

  async function actAndSay(action: PlanAction, work: () => Promise<unknown>, said: PlanDone): Promise<boolean> {
    done.value = null
    const isDone = await act(action, work)
    if (isDone) done.value = said
    return isDone
  }

  // Let go as soon as Ava has the file, before the request is read again: ProofUpload closes
  // when the send ends with nothing left to retry (bug 299).
  async function send(file: File): Promise<void> {
    unsentProof.value = file
    const sendAndLetGo = async (): Promise<void> => {
      await sendProof(file)
      unsentProof.value = null
    }
    await actAndSay('proof', sendAndLetGo, 'proof')
  }

  return {
    ...data,
    isBusy,
    done,
    unsentProof,
    problemFor,
    send,
    signUp: (months: number) => actAndSay('sign-up', () => startRequest('pribadi', months), null),
    retryProof: async () => (unsentProof.value ? send(unsentProof.value) : undefined),
    activate: () => actAndSay('activate', activateNow, 'activated'),
    cancel: () => actAndSay('cancel', cancelRequest, 'cancelled'),
  }
}
