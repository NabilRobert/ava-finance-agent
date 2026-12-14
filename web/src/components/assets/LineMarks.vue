<script setup lang="ts">
// A holding's marks as small chips (board Aset): an estimate from the person's own rate on
// the gold tint, a stale price on the red one, "no price yet" on sunk paper.
import { CircleAlert, CircleOff, Clock } from 'lucide-vue-next'
import type { Component } from 'vue'
import type { LineMark, MarkKind } from '@/lib/holdingLines'

defineProps<{ marks: LineMark[] }>()

const LOOKS: Record<MarkKind, { icon: Component; tone: string }> = {
  estimate: { icon: Clock, tone: 'bg-(--cat-gold-tint) text-(--cat-gold-ink)' },
  stale: { icon: CircleAlert, tone: 'bg-(--cat-red-tint) text-(--cat-red-ink)' },
  noPrice: { icon: CircleOff, tone: 'bg-sunk text-muted' },
}
</script>

<template>
  <span v-if="marks.length" class="flex flex-wrap gap-1.5">
    <span
      v-for="mark in marks"
      :key="mark.kind"
      class="inline-flex items-center gap-1 rounded-[10px] px-2 py-[3px] text-xs font-bold whitespace-nowrap"
      :class="LOOKS[mark.kind].tone"
      :data-test="`mark-${mark.kind}`"
    >
      <component :is="LOOKS[mark.kind].icon" class="size-3" aria-hidden="true" />{{ mark.text }}
    </span>
  </span>
</template>
