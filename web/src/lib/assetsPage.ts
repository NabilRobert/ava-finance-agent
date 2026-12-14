// The Assets page's data (board Aset): today's worth and the month-end history, loaded
// together. A reload after a change keeps what is shown until the new figures arrive, and
// a reload that fails keeps them too; only a first load that fails shows the error.
import { ref } from 'vue'
import { ApiError } from './api'
import { ASSETS_OFF, fetchHistory, fetchWorth, loadAssetsChoice, type Worth, type WorthHistory } from './assets'

export function useAssetsPage() {
  const worth = ref<Worth | null>(null)
  const history = ref<WorthHistory | null>(null)
  const hasFailed = ref(false)

  async function load(): Promise<void> {
    hasFailed.value = false
    try {
      const [shownWorth, shownHistory] = await Promise.all([fetchWorth(), fetchHistory()])
      worth.value = shownWorth
      history.value = shownHistory
    } catch (error) {
      // Switched off elsewhere (the bot) since this page read the choice: read it again, and
      // the page offers to switch on instead of showing an error.
      if (error instanceof ApiError && error.reason === ASSETS_OFF) await loadAssetsChoice()
      else hasFailed.value = worth.value === null
    }
  }

  return { worth, history, hasFailed, load }
}
