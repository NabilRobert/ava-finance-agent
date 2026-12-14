<script setup lang="ts">
// "Nilai sekarang" in the holding drawer (board AsetDrawer): today's value in the display
// face; the quantity times the price used ("10 g × Rp1.642.350/g") with the price's time and
// source, or how an estimate grows; its marks; and the change since buying (AS20).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { HoldingDetail } from '@/lib/assets'
import { lineDetail, lineMarks, lineValue, purchaseText, sourceName } from '@/lib/holdingLines'
import { formatOwnAmount, formatUnitPrice } from '@/lib/holdingUnits'
import type { Currency } from '@/lib/money'
import { dayAndTime } from '@/lib/month'
import LineMarks from './LineMarks.vue'

const props = defineProps<{ detail: HoldingDetail; currency: Currency }>()
const { t, locale } = useI18n()
const line = computed(() => props.detail.line)
const quantity = computed(() => {
  const shown = line.value
  if (!shown) return null
  const amount = formatOwnAmount(shown.amount_minor, shown.unit, locale.value)
  if (shown.price === null || shown.is_estimate) return lineDetail(shown, t, locale.value, props.currency) ?? amount
  return t('assets.drawer.quantity', { amount, price: formatUnitPrice(shown.price, props.currency, shown.unit) })
})
const priceWhen = computed(() => {
  const shown = line.value
  if (!shown?.price_at || shown.is_estimate) return null
  return `${dayAndTime(shown.price_at, locale.value)} · ${sourceName(shown.price_source)}`
})
const bought = computed(() => purchaseText(props.detail, t, locale.value, props.currency))
</script>

<template>
  <div class="flex flex-col gap-1 rounded-[20px] bg-sunk px-4 py-3.5" data-test="holding-value">
    <span class="field-label">{{ $t('assets.drawer.now') }}</span>
    <span class="font-display text-[28px] leading-tight">{{ line ? lineValue(line, currency) : '—' }}</span>
    <span v-if="quantity" class="text-sm font-semibold">{{ quantity }}</span>
    <span v-if="priceWhen" class="text-[13px] text-muted">{{ priceWhen }}</span>
    <LineMarks v-if="line" class="mt-1" :marks="lineMarks(line, t, locale)" />
    <span v-if="bought" class="mt-1 text-[13px] font-semibold" data-test="holding-bought">{{ bought }}</span>
  </div>
</template>
