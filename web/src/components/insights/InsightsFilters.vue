<script setup lang="ts">
// Wawasan's filter bar (boards DesktopWawasan, Wawasan): the span on RangePicker, the kind
// of money, what it's compared with, the currency, and Reset once anything moved. On a
// phone the bar stacks, the kind switch comes first with short labels, and the two switches
// stretch across in the dense size: at full size, with larger text, "The one before" and
// "Year by year" are wider than a 360px screen's column. The page owns every value.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { DayRange, Grain } from '@/lib/dateRange'
import type { Currency } from '@/lib/money'
import type { Option } from '@/lib/options'
import { usePhoneScreen } from '@/lib/screen'
import CurrencySwitch from '@/components/ui/CurrencySwitch.vue'
import RangePicker from '@/components/range/RangePicker.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import type { Kind } from './SpanChart.vue'

export type Compare = 'before' | 'yearAgo'

defineProps<{
  kinds: Option<Kind>[] // the full labels, which the chart's legend uses too
  today: string
  firstDay: string | null
  currencies: Currency[]
  isFiltered: boolean
}>()
const emit = defineEmits<{ reset: [] }>()
const range = defineModel<DayRange>('range', { required: true })
const grain = defineModel<Grain>('grain', { required: true })
const kind = defineModel<Kind>('kind', { required: true })
const compare = defineModel<Compare>('compare', { required: true })
const { t } = useI18n()
const isPhone = usePhoneScreen()

const kindsShort = computed((): Option<Kind>[] => [
  { value: 'spending', label: t('common.out') },
  { value: 'income', label: t('common.in') },
  { value: 'both', label: t('common.all') },
])
const compares = computed((): Option<Compare>[] => [
  { value: 'before', label: t('highlights.compareTo.before') },
  { value: 'yearAgo', label: t('highlights.compareTo.yearAgo') },
])
</script>

<template>
  <div class="flex flex-wrap items-center gap-3 max-md:flex-col max-md:items-stretch max-md:gap-2">
    <!-- Two kind switches, not one: the phone's comes before the span and the desktop's after
         it, and moving one with CSS order would leave the keyboard's order behind. -->
    <SegmentedControl
      v-model="kind"
      class="md:hidden"
      :options="kindsShort"
      :label="$t('entries.direction')"
      stretch
      dense
    />
    <RangePicker v-model:range="range" v-model:grain="grain" :today="today" :first-day="firstDay" />
    <SegmentedControl v-model="kind" class="max-md:hidden" :options="kinds" :label="$t('entries.direction')" />
    <SegmentedControl
      v-model="compare"
      :options="compares"
      :label="$t('highlights.compare')"
      :stretch="isPhone"
      :dense="isPhone"
    />
    <CurrencySwitch :available="currencies" />
    <button
      v-if="isFiltered"
      class="w-fit text-[15px] whitespace-nowrap text-plum-ink md:ml-auto"
      @click="emit('reset')"
    >
      {{ $t('insights.reset') }}
    </button>
  </div>
</template>
