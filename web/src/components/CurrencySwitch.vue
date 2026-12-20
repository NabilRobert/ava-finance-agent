<script setup lang="ts">
// The Rp / ¥ switch (D39): which currency the page's totals and charts show. It appears only
// when there are entries in both, and never in a business's view, which is rupiah only.
import type { Option } from '@/lib/options'
import { computed } from 'vue'
import { shownCurrency } from '@/lib/currency'
import { CURRENCIES, currencySymbol, type Currency } from '@/lib/money'
import { session } from '@/lib/session'
import SegmentedControl from './SegmentedControl.vue'

const props = defineProps<{ available: Currency[] }>()
const options: Option<Currency>[] = CURRENCIES.map((currency) => ({ value: currency, label: currencySymbol(currency) }))
const isShown = computed(() => !session.businessId && props.available.length > 1)
const chosen = computed<Currency>({
  get: () => shownCurrency(props.available),
  set: (value) => (session.currency = value),
})
</script>

<template>
  <SegmentedControl
    v-if="isShown"
    v-model="chosen"
    :options="options"
    :label="$t('add.currency')"
    data-test="currency-switch"
  />
</template>
