// One action at a time behind a button: busy while it runs, and its failure in the person's
// words for the ProblemNote under it. Shared by the deletions, the holding drawer, Account's
// assets section and the own-list manager, which each wrote this try/finally themselves.
// `wordsOf` turns a failure into words; most use the usual message, the lists their own.
import { ref } from 'vue'
import { failureMessage } from './failure'

export function useBusyAction(wordsOf: (error: unknown) => string = failureMessage) {
  const isBusy = ref(false)
  const problem = ref('')

  // True when the work finished; false when it failed and `problem` says why.
  async function run(work: () => Promise<unknown>): Promise<boolean> {
    isBusy.value = true
    problem.value = ''
    try {
      await work()
      return true
    } catch (error) {
      problem.value = wordsOf(error)
      return false
    } finally {
      isBusy.value = false
    }
  }

  return { isBusy, problem, run }
}
