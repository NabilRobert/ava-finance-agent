// Asking for an email code behind Cloudflare's check (D74). Shared by the sign-in page, the
// code page's "send again" and Account's add-email, which would each write it otherwise;
// each passes its own way to ask (`ask`), the sign-in one by default.
// The page puts a TurnstileBox in its template with ref="turnstile" and @token="onToken":
// a token is good for one send, so the widget is reset after each. When the server says
// too many codes (429), sending waits out the minutes it gives. The sign-in page's password
// spends the same token (`token`, then `resetCheck`), since password sign-in passes the check too.
import { computed, onBeforeUnmount, readonly, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { askEmailCode, emailFailureMessage, numberIn, TOO_MANY, type CodeAsker, type CodeSent } from './emailSignin'
import { ApiError } from './api'
import type { Lang } from './preferences'

const MS_PER_MINUTE = 60_000

export function useCodeRequest(ask: CodeAsker = askEmailCode) {
  const { locale } = useI18n()
  const token = ref<string | null>(null)
  const turnstile = useTemplateRef<{ reset: () => void }>('turnstile')
  const isSending = ref(false)
  const isWaiting = ref(false) // too many codes: the button stays off for the server's minutes
  const problem = ref('')
  let waitTimer: ReturnType<typeof setTimeout> | undefined
  const canSend = computed(() => token.value !== null && !isSending.value && !isWaiting.value)

  function onToken(value: string | null): void {
    token.value = value
  }

  function resetCheck(): void {
    token.value = null
    turnstile.value?.reset()
  }

  function waitAfter(error: unknown): void {
    if (!(error instanceof ApiError) || error.status !== TOO_MANY) return
    isWaiting.value = true
    const minutes = numberIn(error, 'minutes_left') ?? 1
    waitTimer = setTimeout(() => (isWaiting.value = false), minutes * MS_PER_MINUTE)
  }

  // The code's details when one was sent; null when it wasn't, and `problem` says why.
  async function send(email: string): Promise<CodeSent | null> {
    if (!canSend.value || token.value === null) return null
    isSending.value = true
    problem.value = ''
    try {
      return await ask(email, locale.value as Lang, token.value)
    } catch (error) {
      problem.value = emailFailureMessage(error)
      waitAfter(error)
      return null
    } finally {
      isSending.value = false
      resetCheck()
    }
  }

  onBeforeUnmount(() => clearTimeout(waitTimer))

  return { isSending, isWaiting, problem, canSend, onToken, send, token: readonly(token), resetCheck }
}
