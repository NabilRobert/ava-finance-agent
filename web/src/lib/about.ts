// How Yosan works, in three steps, for both About pages: the one inside the app
// (AboutPage) and the public one anyone may open from the sign-in email (PublicAboutPage).
// The words are message keys under about.steps (src/i18n); `chats` names where to write
// (whatsapp.ts: useChatNames).
import { computed, toValue, type ComputedRef, type MaybeRefOrGetter } from 'vue'
import { useI18n } from 'vue-i18n'

const STEPS = ['write', 'draft', 'save'] as const

/** One step of how Yosan works: what happens, and a line on it. */
export interface AboutStep {
  title: string
  note: string
}

export function useAboutSteps(chats: MaybeRefOrGetter<string>): ComputedRef<AboutStep[]> {
  const { t } = useI18n()
  return computed(() =>
    STEPS.map((step) => ({
      title: t(`about.steps.${step}`),
      note: t(`about.steps.${step}Note`, { chats: toValue(chats) }),
    })),
  )
}
