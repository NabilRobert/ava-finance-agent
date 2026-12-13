<script setup lang="ts">
// A table column's header that opens a small panel under it: the column's name with an
// icon, brand-coloured with an optional badge while the column narrows or orders the rows.
// The name never truncates: in a narrow column (Receipt) it spills into the empty header
// space beside it. The panel opens in a layer above the page (Teleport), because the table
// cards clip what spills out of them; a tap outside or Escape closes it. ColumnFilter and
// AmountFilter fill the panel.
import { onBeforeUnmount, ref, type Component } from 'vue'

const PANEL_WIDTH = 240 // px, as PickerMenu's min-w-56 plus room for a tick
const GAP = 6 // px between the header and the panel
const EDGE = 16 // px kept clear of the screen's edge, the page's side gutter

defineProps<{ column: string; label: string; icon: Component; isActive: boolean; badge?: string }>()
const isOpen = ref(false)
const button = ref<HTMLButtonElement | null>(null)
const place = ref({ top: 0, left: 0 })

function placeUnder(): void {
  const box = button.value?.getBoundingClientRect()
  if (!box) return
  const rightmost = window.innerWidth - PANEL_WIDTH - EDGE
  place.value = { top: box.bottom + GAP, left: Math.max(EDGE, Math.min(box.left, rightmost)) }
}

function onKey(event: KeyboardEvent): void {
  if (event.key === 'Escape') close()
}

function open(): void {
  placeUnder()
  isOpen.value = true
  window.addEventListener('keydown', onKey)
  window.addEventListener('resize', close)
}

function close(): void {
  isOpen.value = false
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('resize', close)
}

onBeforeUnmount(close)
</script>

<template>
  <button
    ref="button"
    type="button"
    class="inline-flex shrink-0 items-center gap-1 whitespace-nowrap uppercase hover:text-ink"
    :class="isActive ? 'text-brand-ink' : ''"
    :aria-label="label"
    :aria-expanded="isOpen"
    data-test="column-filter"
    @click="isOpen ? close() : open()"
  >
    <span>{{ column }}</span>
    <component :is="icon" class="size-3.5 shrink-0" :stroke-width="isActive ? 2.75 : 2" aria-hidden="true" />
    <span v-if="badge" class="tabular-nums">{{ badge }}</span>
  </button>
  <Teleport to="body">
    <div v-if="isOpen" class="fixed inset-0 z-20" @click="close" />
    <div
      v-if="isOpen"
      class="fixed z-30 flex max-h-80 flex-col overflow-y-auto rounded-2xl border border-line bg-card p-1.5 text-[15px] font-normal tracking-normal normal-case shadow-(--shadow-pop) animate-drop"
      :style="{ top: `${place.top}px`, left: `${place.left}px`, width: `${PANEL_WIDTH}px` }"
      data-test="column-filter-menu"
    >
      <slot />
    </div>
  </Teleport>
</template>
