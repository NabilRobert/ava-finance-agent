<script setup lang="ts">
// A row of small figures, each a label, a value and an optional note under it: Wawasan's
// quick stats for a span, two across (component sheet: StatTiles).
export interface StatTile {
  key: string
  label: string
  value: string
  note?: string
  tone?: 'pos' | 'neg' // the value in the income or spending colour
  isNoteAlert?: boolean // a note that needs doing ("1 tanpa kategori"), in the spending colour
}

defineProps<{ tiles: StatTile[] }>()
</script>

<template>
  <dl class="m-0 grid grid-cols-2 gap-3">
    <div
      v-for="tile in tiles"
      :key="tile.key"
      class="card flex min-w-0 flex-col gap-1.5 rounded-[20px] px-4 py-3.5"
      :data-test="`stat-${tile.key}`"
    >
      <dt class="text-[13px] text-muted">{{ tile.label }}</dt>
      <dd
        class="m-0 truncate text-base font-bold"
        :class="{ 'text-pos': tile.tone === 'pos', 'text-neg': tile.tone === 'neg' }"
      >
        {{ tile.value }}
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
