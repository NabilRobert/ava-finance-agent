<script setup lang="ts">
// One holding in the Assets page's lists (board Aset): its kind's round icon, its name and
// value, its kind and own amount, the price used with its time and source (or how an
// estimate grows), and its marks: an estimate from the person's own rate, a stale price, no
// price yet, and its share of its side (HoldingList). A row just added rises in
// (AsetAddSuccess: ok-rise). Tapping opens the drawer.
// A holding of the person's own kind (D61) takes that kind's name, colour and icon.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { WorthLine } from '@/lib/assets'
import { lookOfHolding, type CustomKind } from '@/lib/customKinds'
import { lineDetail, lineMarks, lineMeta, lineValue } from '@/lib/holdingLines'
import type { Currency } from '@/lib/money'
import { percentText, type ShownPercent } from '@/lib/shares'
import LineMarks from './LineMarks.vue'

// percent: its share of its side's total; null with no value yet (or not given).
const props = defineProps<{
  line: WorthLine
  currency: Currency
  customKinds: CustomKind[]
  isNew?: boolean
  percent?: ShownPercent | null
}>()
const emit = defineEmits<{ open: [line: WorthLine] }>()
const { t, locale } = useI18n()
const look = computed(() => lookOfHolding(props.line, props.customKinds))
const meta = computed(() => lineMeta(props.line, t, locale.value, props.customKinds))
const detail = computed(() => lineDetail(props.line, t, locale.value, props.currency))
const marks = computed(() => lineMarks(props.line, t, locale.value))
</script>

<template>
  <button
    type="button"
    class="flex w-full items-start gap-3 border-b border-line py-3 text-left text-ink last:border-b-0"
    :class="isNew ? 'ok-rise' : ''"
    :data-test="isNew ? 'holding-new' : 'holding-row'"
    @click="emit('open', line)"
  >
    <span
      class="grid size-11 shrink-0 place-items-center rounded-full"
      :style="{ background: look.tint, color: look.ink }"
      aria-hidden="true"
    >
      <component :is="look.icon" class="cat-ic size-5" />
    </span>
    <span class="flex min-w-0 flex-1 flex-col gap-px">
      <span class="flex items-baseline justify-between gap-2.5">
        <span class="truncate text-[15px] font-semibold">{{ line.name }}</span>
        <span class="text-[15px] font-bold whitespace-nowrap" data-test="holding-value">{{
          lineValue(line, currency)
        }}</span>
      </span>
      <span class="flex items-baseline justify-between gap-2.5 text-[13px] text-muted">
        <span>{{ meta }}</span>
        <span v-if="percent != null" class="whitespace-nowrap" data-test="holding-share">{{
          percentText(percent, t)
        }}</span>
      </span>
      <span v-if="detail" class="text-[12.5px] leading-[1.4] text-muted">{{ detail }}</span>
      <LineMarks class="mt-1" :marks="marks" />
    </span>
  </button>
</template>
