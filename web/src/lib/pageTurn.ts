// Which way the page turns when moving between pages (the design's "Pindah halaman"):
// forward turns from the spine, going back turns the other way. vue-router keeps each
// history entry's position in history.state, which tells back from forward.
import { ref } from 'vue'
import type { Router } from 'vue-router'

export type Turn = 'page-turn' | 'page-turn-back'

export function usePageTurn(router: Router) {
  const turn = ref<Turn>('page-turn')
  let lastPosition = Number(window.history.state?.position ?? 0)
  router.afterEach(() => {
    const position = Number(window.history.state?.position ?? lastPosition + 1)
    turn.value = position < lastPosition ? 'page-turn-back' : 'page-turn'
    lastPosition = position
  })
  return turn
}
