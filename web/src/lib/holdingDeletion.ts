// Deleting a person's holdings (D57; boards AsetOff, AsetDelete1–4): the facts the steps
// show in the person's own numbers, the typed word that confirms, and asking or undoing the
// deletion. Asking switches assets off at once; the owner job deletes after the grace
// period, and until then Account shows the date and an undo. The bot's reminder the day
// before is the fifth step.
import { reactive } from 'vue'
import { fetchDeletion, askDeletion, loadAssetsChoice, undoDeletion, type DeletionFacts } from './assets'
import { failureMessage } from './failure'

export const DELETE_STEPS = 4 // on the web; the fifth is the bot's reminder
export const BACKUP_DAYS = 7 // a deleted holding leaves the backups within a week (rule 9)
export const EXPORT_URL = '/api/export' // the export, holdings and their history included (D57)

export const deletionState = reactive({
  facts: null as DeletionFacts | null,
  isBusy: false,
  problem: '',
  isJustUndone: false,
})

export async function loadDeletionFacts(): Promise<void> {
  try {
    deletionState.facts = await fetchDeletion()
  } catch {
    deletionState.facts = null // Account then offers only what it knows: on or off
  }
}

// "riwayat 10 bulan": the months from the first holding's to today's, both counted.
export function monthsOfHistory(since: string, today: string): number {
  const [fromYear = 0, fromMonth = 1] = since.split('-').map(Number)
  const [toYear = 0, toMonth = 1] = today.split('-').map(Number)
  return Math.max(1, (toYear - fromYear) * 12 + (toMonth - fromMonth) + 1)
}

// The word in the person's own language, as the bot takes it: spaces and case don't matter.
export function isDeleteWord(typed: string, word: string): boolean {
  return typed.trim().toLocaleLowerCase() === word.toLocaleLowerCase()
}

async function run(work: () => Promise<void>): Promise<boolean> {
  deletionState.isBusy = true
  deletionState.problem = ''
  try {
    await work()
    return true
  } catch (error) {
    deletionState.problem = failureMessage(error)
    return false
  } finally {
    deletionState.isBusy = false
  }
}

export function scheduleDeletion(): Promise<boolean> {
  return run(async () => {
    await askDeletion()
    deletionState.isJustUndone = false
    await Promise.all([loadDeletionFacts(), loadAssetsChoice()])
  })
}

export function cancelDeletion(): Promise<boolean> {
  return run(async () => {
    await undoDeletion()
    deletionState.isJustUndone = true
    await loadDeletionFacts()
  })
}
