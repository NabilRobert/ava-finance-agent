<script setup lang="ts">
// "Dimiliki" or "Utang" (board Aset): the side's total beside its heading, how many holdings
// it has, then each one's row with its share of the side's total. A holding just added is
// marked, so it rises in.
import { computed } from 'vue'
import type { WorthLine } from '@/lib/assets'
import type { CustomKind } from '@/lib/customKinds'
import type { HoldingSide } from '@/lib/holdingKinds'
import { holdingShares } from '@/lib/holdingLines'
import { formatMoney, type Currency } from '@/lib/money'
import HoldingRow from './HoldingRow.vue'

const props = defineProps<{
  side: HoldingSide
  lines: WorthLine[]
  total: number
  currency: Currency
  customKinds: CustomKind[]
  newId?: string | null
}>()
const emit = defineEmits<{ open: [line: WorthLine] }>()
const shares = computed(() => holdingShares(props.lines))
const shownTotal = computed(() => formatMoney(props.side === 'owed' ? -props.total : props.total, props.currency))
</script>

<template>
  <section class="card flex flex-col px-[22px] pt-5 pb-1.5" :data-test="`list-${side}`">
    <div class="flex items-baseline justify-between gap-2.5">
      <h2 class="m-0 text-xl">{{ $t(`assets.sides.${side}`) }}</h2>
      <span class="text-[15px] font-bold" :class="side === 'owed' ? 'text-neg' : ''">{{ shownTotal }}</span>
    </div>
    <span class="text-[13px] text-muted">{{ $t('assets.count', { n: lines.length }, lines.length) }}</span>
    <HoldingRow
      v-for="(line, index) in lines"
      :key="line.holding_id"
      :line="line"
      :percent="shares[index] ?? null"
      :currency="currency"
      :custom-kinds="customKinds"
      :is-new="line.holding_id === newId"
      @open="emit('open', $event)"
    />
  </section>
</template>
