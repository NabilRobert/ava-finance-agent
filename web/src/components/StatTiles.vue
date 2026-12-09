<script setup lang="ts">
// A row of small figures, each a label, a value and an optional note under it: Wawasan's
// quick stats for a span, two across.
export interface StatTile {
  key: string
  label: string
  value: string
  note?: string
}

defineProps<{ tiles: StatTile[] }>()
</script>

<template>
  <dl class="m-0 grid grid-cols-2 gap-3">
    <div
      v-for="tile in tiles"
      :key="tile.key"
      class="flex min-w-0 flex-col gap-1 rounded-xs border border-line px-4 py-3"
      :data-test="`stat-${tile.key}`"
    >
      <dt class="text-[13px] tracking-[0.06em] text-muted uppercase">{{ tile.label }}</dt>
      <dd class="m-0 truncate text-xl font-semibold">{{ tile.value }}</dd>
      <dd v-if="tile.note" class="m-0 truncate text-sm text-muted">{{ tile.note }}</dd>
    </div>
  </dl>
</template>
