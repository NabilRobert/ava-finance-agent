<script setup lang="ts">
// A search field: a magnifier inside on the left, and a ✕ that empties it once something is
// typed (Escape empties it too). The page decides what the text searches.
//
// What's typed reaches the page only once typing pauses (SEARCH_PAUSE_MS), so the table
// doesn't redraw at every letter; Enter, ✕ and Escape apply at once. The field keeps its
// own text meanwhile, and takes the page's when the page changes it (its "show every entry").
// While it waits, a spinner stands in for the magnifier, a line sweeps along the field's
// bottom (motion.css) and `waiting` is true, so the page can show the table is about to change.
import { LoaderCircle, Search, X } from 'lucide-vue-next'
import { onBeforeUnmount, ref, watch } from 'vue'

const SEARCH_PAUSE_MS = 1000 // how long typing has to stop before the search runs

defineProps<{ label: string; placeholder: string; clearLabel: string }>()
const searched = defineModel<string>({ required: true })
const isWaiting = defineModel<boolean>('waiting', { default: false })
const typed = ref(searched.value)
let pauseTimer: ReturnType<typeof setTimeout> | undefined

function stopWaiting(): void {
  clearTimeout(pauseTimer)
  pauseTimer = undefined
  isWaiting.value = false
}

function searchNow(text: string): void {
  stopWaiting()
  typed.value = text
  searched.value = text
}

function onType(text: string): void {
  typed.value = text
  stopWaiting()
  if (text === searched.value) return // typed back to what's searched: nothing to wait for
  isWaiting.value = true
  pauseTimer = setTimeout(() => searchNow(typed.value), SEARCH_PAUSE_MS)
}

watch(searched, (text) => {
  if (text !== typed.value && pauseTimer === undefined) typed.value = text
})
onBeforeUnmount(stopWaiting)
</script>

<template>
  <div class="relative flex items-center">
    <LoaderCircle
      v-if="isWaiting"
      class="pointer-events-none absolute left-3.5 size-4 text-brand-ink motion-safe:animate-spin"
      aria-hidden="true"
      data-test="search-waiting"
    />
    <Search v-else class="pointer-events-none absolute left-3.5 size-4 text-muted" aria-hidden="true" />
    <input
      :value="typed"
      type="search"
      class="field h-11 w-full pr-10 pl-10 focus:border-brand [&::-webkit-search-cancel-button]:hidden"
      :aria-label="label"
      :placeholder="placeholder"
      enterkeyhint="search"
      data-test="search"
      @input="onType(($event.target as HTMLInputElement).value)"
      @keydown.enter="searchNow(typed)"
      @keydown.esc="searchNow('')"
    />
    <span v-if="isWaiting" class="search-sweep" aria-hidden="true" data-test="search-sweep" />
    <button
      v-if="typed"
      type="button"
      class="absolute right-2 grid size-7 place-items-center rounded-lg text-muted hover:bg-sunk hover:text-ink"
      :aria-label="clearLabel"
      @click="searchNow('')"
    >
      <X class="size-4" aria-hidden="true" />
    </button>
  </div>
</template>
