<script setup lang="ts" generic="T extends string">
// A table column's header that filters it: the column's name with a funnel, opening a
// checklist of its values. Several can be ticked; none ticked lets everything through. While
// some are ticked the funnel turns brand-coloured with their count. The name never
// truncates: in a narrow column (Receipt) it spills into the empty header space beside it.
// The checklist opens in a layer above the page (Teleport), because the table cards clip
// what spills out of them.
import { Check, ListFilter } from 'lucide-vue-next'
import { computed, onBeforeUnmount, ref } from 'vue'
import type { ColumnOption } from '@/lib/columnFilters'

const MENU_WIDTH = 240 // px, as PickerMenu's min-w-56 plus room for a tick
const GAP = 6 // px between the header and the checklist
const EDGE = 16 // px kept clear of the screen's edge, the page's side gutter

defineProps<{ column: string; label: string; options: ColumnOption<T>[]; clearLabel: string }>()
const ticked = defineModel<T[]>({ required: true })
const isOpen = ref(false)
const button = ref<HTMLButtonElement | null>(null)
const place = ref({ top: 0, left: 0 })
const isActive = computed(() => ticked.value.length > 0)

function placeUnder(): void {
  const box = button.value?.getBoundingClientRect()
  if (!box) return
  const rightmost = window.innerWidth - MENU_WIDTH - EDGE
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

function toggle(value: T): void {
  ticked.value = ticked.value.includes(value) ? ticked.value.filter((each) => each !== value) : [...ticked.value, value]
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
    <ListFilter class="size-3.5 shrink-0" :stroke-width="isActive ? 2.75 : 2" aria-hidden="true" />
    <span v-if="isActive" class="tabular-nums">{{ ticked.length }}</span>
  </button>
  <Teleport to="body">
    <div v-if="isOpen" class="fixed inset-0 z-20" @click="close" />
    <div
      v-if="isOpen"
      class="fixed z-30 flex max-h-80 flex-col overflow-y-auto rounded-2xl border border-line bg-card p-1.5 text-[15px] font-normal tracking-normal normal-case shadow-(--shadow-pop) animate-drop"
      :style="{ top: `${place.top}px`, left: `${place.left}px`, width: `${MENU_WIDTH}px` }"
      data-test="column-filter-menu"
    >
      <ul class="m-0 flex list-none flex-col p-0" role="listbox" aria-multiselectable="true" :aria-label="label">
        <li v-for="option in options" :key="option.value">
          <button
            type="button"
            class="flex h-10 w-full items-center gap-2.5 rounded-xl px-2.5 text-left text-ink hover:bg-sunk"
            :class="ticked.includes(option.value) ? 'bg-sunk font-semibold' : ''"
            role="option"
            :aria-selected="ticked.includes(option.value)"
            @click="toggle(option.value)"
          >
            <span v-if="option.color" class="size-2.5 shrink-0 rounded-[3px]" :style="{ background: option.color }" />
            {{ option.label }}
            <Check v-if="ticked.includes(option.value)" class="ml-auto size-4 text-brand-ink" aria-hidden="true" />
          </button>
        </li>
      </ul>
      <button
        v-if="isActive"
        type="button"
        class="mt-1 h-10 rounded-xl border-t border-line px-2.5 text-left font-semibold text-brand-ink hover:bg-sunk"
        @click="ticked = []"
      >
        {{ clearLabel }}
      </button>
    </div>
  </Teleport>
</template>
