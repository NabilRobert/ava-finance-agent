<script setup lang="ts">
// A row of small figures, each a label, a value and an optional note under it: Wawasan's
// quick stats for a span, two across (component sheet: StatTiles). Values roll like an
// odometer; while isLoading they show as zeros (OdometerAmount) and roll in once loaded.
import type { Component } from 'vue'
import OdometerAmount from './OdometerAmount.vue'

export interface StatTile {
  key: string
  label: string
  value: string
  note?: string
  tone?: 'pos' | 'neg' // the value in the income or spending colour
  icon?: Component // Home's tiles: a round icon on the tone's tint, and a bigger value
  isNoteAlert?: boolean // a note that needs doing ("1 tanpa kategori"), in the spending colour
}

defineProps<{ tiles: StatTile[]; isLoading?: boolean }>()
</script>

<template>
  <dl class="m-0 grid grid-cols-2 gap-3">
    <div
      v-for="tile in tiles"
      :key="tile.key"
      class="card @container flex min-w-0 flex-col rounded-[20px]"
      :class="tile.icon ? 'gap-2.5 p-4' : 'gap-1.5 px-4 py-3.5'"
      :data-test="`stat-${tile.key}`"
    >
      <dt class="text-[13px] text-muted">{{ tile.label }}</dt>
      <dd
        class="m-0 truncate text-base font-bold"
        :class="{ 'text-pos': tile.tone === 'pos', 'text-neg': tile.tone === 'neg' }"
      >
        <OdometerAmount :text="tile.value" :is-loading="isLoading" />
      </dd>
      <dd
        v-if="tile.note"
        class="m-0 truncate text-[13px]"
        :class="tile.isNoteAlert ? 'font-semibold text-neg' : 'text-muted'"
      >
        {{ tile.note }}
      </dd>
    </div>
  </dl>
</template>
