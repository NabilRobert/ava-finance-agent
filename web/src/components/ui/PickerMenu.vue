<script setup lang="ts" generic="T extends string">
// A button showing the current choice with a chevron, opening a short menu: the
// design's month and category filters. The current row is checked on sunk paper. icon
// leads the button (the calendar on Catatan's phone month button); chipOnPhone makes it a
// filter chip on a phone, full size on a desktop (board Activity). The menu opens to the
// right, or to the left when a chip near the screen's right edge leaves it too little room:
// a menu past the edge would widen the page, and a phone would zoom out while it's open.
import { Check, ChevronDown } from 'lucide-vue-next'
import { computed, ref, type Component } from 'vue'
import { MENU_MIN_REM } from '@/lib/menuWidth'

export interface PickerOption<V> {
  value: V
  label: string
  color?: string // a category's colour square
}

const props = defineProps<{
  options: PickerOption<T>[]
  label: string
  short?: string
  icon?: Component
  chipOnPhone?: boolean
}>()
const model = defineModel<T>({ required: true })
const isOpen = ref(false)
const opensLeft = ref(false)
const root = ref<HTMLElement | null>(null)
const current = computed(() => props.options.find((option) => option.value === model.value))

function toggle(): void {
  isOpen.value = !isOpen.value
  if (!isOpen.value || !root.value) return
  const rem = parseFloat(getComputedStyle(document.documentElement).fontSize)
  const room = document.documentElement.clientWidth - root.value.getBoundingClientRect().left
  opensLeft.value = room < MENU_MIN_REM * rem
}

function choose(value: T): void {
  model.value = value
  isOpen.value = false
}
</script>

<template>
  <div ref="root" class="relative">
    <button
      type="button"
      class="flex w-full items-center justify-between border bg-card font-semibold whitespace-nowrap"
      :class="[
        isOpen ? 'border-brand' : 'border-line',
        'h-11 gap-4 rounded-[14px] px-3.5 text-[15px]',
        chipOnPhone ? 'max-md:h-[34px] max-md:gap-1.5 max-md:rounded-xl max-md:px-3 max-md:text-[13px]' : '',
      ]"
      :aria-label="label"
      :aria-expanded="isOpen"
      @click="toggle"
    >
      <span class="flex min-w-0 items-center gap-2">
        <component :is="icon" v-if="icon" class="size-4 shrink-0 text-muted" aria-hidden="true" />
        <span v-if="current?.color" class="size-2.5 shrink-0 rounded-[3px]" :style="{ background: current.color }" />
        <span class="truncate">{{ short ?? current?.label }}</span>
      </span>
      <ChevronDown class="size-4 shrink-0 text-muted" aria-hidden="true" />
    </button>
    <div v-if="isOpen" class="fixed inset-0 z-20" @click="isOpen = false" />
    <!-- The menu is never wider than the screen less the page's side padding on both sides,
         so a menu opened from either edge stays on screen. -->
    <ul
      v-if="isOpen"
      class="absolute top-12 z-30 m-0 flex max-h-80 w-full max-w-[calc(100vw-2*var(--spacing-page-side))] list-none flex-col overflow-y-auto rounded-2xl border border-line bg-card p-1.5 shadow-(--shadow-pop) animate-drop"
      :class="opensLeft ? 'right-0' : 'left-0'"
      :style="{ minWidth: `${MENU_MIN_REM}rem` }"
      role="listbox"
      :aria-label="label"
    >
      <li v-for="option in options" :key="option.value">
        <button
          type="button"
          class="flex h-10 w-full items-center gap-2.5 rounded-xl px-2.5 text-left text-[15px] hover:bg-sunk"
          :class="option.value === model ? 'bg-sunk font-semibold' : ''"
          role="option"
          :aria-selected="option.value === model"
          @click="choose(option.value)"
        >
          <span v-if="option.color" class="size-2.5 shrink-0 rounded-[3px]" :style="{ background: option.color }" />
          {{ option.label }}
          <Check v-if="option.value === model" class="ml-auto size-4 text-brand-ink" aria-hidden="true" />
        </button>
      </li>
    </ul>
  </div>
</template>
