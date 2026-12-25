// The choices Proses Yosan and its Logs page filter by (D33, D101): the kinds of request,
// where they came from and the categories, in the interface language. Who can be picked differs: the window's people
// on Proses Yosan, everyone let in on the Logs page.
import { computed, type ComputedRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type { PickerOption } from '@/components/ui/PickerMenu.vue'
import { CHANNELS, type Channel } from './activity'
import { colorOf, INCOME_CATEGORIES, SPENDING_CATEGORIES } from './categories'

// Every kind Ava records (src/ava/metadata/vocabulary.py: RequestKind), assets' included (D55).
export const REQUEST_KINDS = ['ask', 'draft', 'confirm', 'attach', 'holding_draft', 'holding_confirm'] as const

export interface RunChoices {
  kinds: ComputedRef<PickerOption<string>[]>
  channels: ComputedRef<PickerOption<Channel | ''>[]>
  categories: ComputedRef<PickerOption<string>[]>
}

export function useRunChoices(): RunChoices {
  const { t } = useI18n()
  const kinds = computed(() => [
    { value: '', label: t('activity.allKinds') },
    ...REQUEST_KINDS.map((value) => ({ value, label: t(`activity.kinds.${value}`) })),
  ])
  const channels = computed<PickerOption<Channel | ''>[]>(() => [
    { value: '', label: t('activity.allChannels') },
    ...CHANNELS.map((value) => ({ value, label: t(`activity.channels.${value}`) })),
  ])
  const categories = computed(() => [
    { value: '', label: t('common.allCategories') },
    ...[...SPENDING_CATEGORIES, ...INCOME_CATEGORIES].map((value) => ({ value, label: value, color: colorOf(value) })),
  ])
  return { kinds, channels, categories }
}
