<script setup lang="ts">
// Where the prices come from, at the foot of the Assets page (board Aset, D53): a link to
// goldprice.dev wherever its prices show (its terms ask for one), the exchange-rate sources
// used, how often they're fetched, and that Yosan never advises (D56).
import { computed } from 'vue'
import type { Worth } from '@/lib/assets'
import { CREDIT_URL, FETCH_EVERY_HOURS, PRICE_SOURCES, rateSources, showsCredit } from '@/lib/holdingLines'

const props = defineProps<{ worth: Worth }>()
const rates = computed(() => rateSources(props.worth).join(', '))
const creditName = PRICE_SOURCES.goldprice_dev
</script>

<template>
  <p class="m-0 px-1 text-[13px] leading-normal text-muted" data-test="price-sources">
    <template v-if="showsCredit(worth)"
      >{{ $t('assets.sources.prices') }}
      <a :href="CREDIT_URL" target="_blank" rel="noopener" data-test="price-credit">{{ creditName }}</a> ·
    </template>
    <template v-if="rates">{{ $t('assets.sources.rates', { sources: rates }) }} </template>
    {{ $t('assets.sources.note', { hours: FETCH_EVERY_HOURS }) }}
  </p>
</template>
