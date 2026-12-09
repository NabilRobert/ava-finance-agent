// What Proses Yosan says about one story (a request and, for a draft, the save that kept
// it), shared by its row and the desktop's story panel: when, who, where, what it came to,
// how long it took and what it cost, and the dictionary's word for a kind, status, channel
// or grader (a name the dictionary doesn't know yet shows as it's stored).
import { computed, type ComputedRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { dollars, duration, requestCost, type ActivityRequest } from './activity'
import { outcomeOf } from './activityStories'
import { handle } from './person'
import { LOCALES } from './preferences'

export interface StoryProps {
  request: ActivityRequest
  save?: ActivityRequest | null
}

// The status pill's colours, from the boards: done in mint, failed in blush, refused on the
// sunk colour in the accent, still running on the sunk colour.
export const STATUS_TONES: Record<string, string> = {
  succeeded: 'bg-(--color-mint) text-on-gold',
  failed: 'bg-(--color-blush) text-on-gold',
  refused: 'bg-sunk text-plum-ink',
  running: 'bg-sunk text-muted',
}

export function useRequestFacts(props: StoryProps) {
  const { locale, te, t } = useI18n()
  const word = (group: string, key: string): string =>
    te(`activity.${group}.${key}`) ? t(`activity.${group}.${key}`) : key
  const outcome = computed(() => outcomeOf({ request: props.request, save: props.save ?? null }))
  const outcomeText: ComputedRef<string> = computed(() => {
    const said = t(`activity.outcomes.${outcome.value.key}`)
    return outcome.value.detail ? `${said}: ${outcome.value.detail}` : said
  })
  const where = computed(() => {
    const scope = props.request.for_business ? t('activity.business') : t('activity.personal')
    const channel = props.request.details?.channel
    return channel ? `${scope} · ${word('channels', channel)}` : scope
  })
  const time = computed(() =>
    new Date(props.request.started_at).toLocaleString(LOCALES[locale.value], {
      day: 'numeric',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    }),
  )
  return {
    word,
    outcomeText,
    where,
    time,
    who: computed(() => props.request.person?.display_name ?? props.request.who),
    whoHandle: computed(() => handle(props.request.person?.username)),
    latency: computed(() => duration(props.request.latency_ms, locale.value)),
    cost: computed(() => dollars(requestCost(props.request) + (props.save ? requestCost(props.save) : 0))),
  }
}
