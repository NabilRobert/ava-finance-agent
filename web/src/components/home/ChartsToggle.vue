<script setup lang="ts">
// Hides or shows the overview's charts (Home's donut, the 12 months, the pace chart and a
// business's 14 days), for people who'd rather read the numbers. The page remembers the
// choice in this browser (lib/preferences.ts).
import { ChartColumn, EyeOff } from 'lucide-vue-next'

const isHidden = defineModel<boolean>({ required: true })
</script>

<template>
  <button
    type="button"
    class="inline-flex h-9 items-center gap-1.5 rounded-xl border border-line bg-card px-3 text-[13px] font-semibold text-muted hover:text-ink"
    :aria-pressed="isHidden"
    data-test="charts-toggle"
    @click="isHidden = !isHidden"
  >
    <ChartColumn v-if="isHidden" class="size-4" aria-hidden="true" />
    <EyeOff v-else class="size-4" aria-hidden="true" />
    {{ isHidden ? $t('home.showCharts') : $t('home.hideCharts') }}
  </button>
</template>
