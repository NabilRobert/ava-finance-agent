<script setup lang="ts">
// This month at a glance, on the brand card: spent, earned, and what's left.
import { computed } from 'vue'
import { formatMoney } from '@/lib/money'
import type { EntryList } from '@/lib/types'

const props = defineProps<{ list: EntryList; monthLabel: string }>()
const spent = computed(() => props.list.totals_minor_units.spending?.IDR ?? 0)
const earned = computed(() => props.list.totals_minor_units.income?.IDR ?? 0)
</script>

<template>
  <section class="rounded-3xl bg-gradient-to-br from-brand to-plum p-6 text-white shadow-md">
    <p class="text-sm text-white/75">Left this month · {{ monthLabel }}</p>
    <p class="mt-1 text-3xl font-semibold tabular-nums" data-test="net">{{ formatMoney(earned - spent, 'IDR') }}</p>
    <dl class="mt-5 grid grid-cols-2 gap-3 text-sm">
      <div class="rounded-2xl bg-white/15 p-3">
        <dt class="text-white/75">Spent</dt>
        <dd class="font-semibold tabular-nums">{{ formatMoney(spent, 'IDR') }}</dd>
      </div>
      <div class="rounded-2xl bg-white/15 p-3">
        <dt class="text-white/75">Income</dt>
        <dd class="font-semibold tabular-nums">{{ formatMoney(earned, 'IDR') }}</dd>
      </div>
    </dl>
  </section>
</template>
