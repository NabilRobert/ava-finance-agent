<script setup lang="ts">
// A search field: a magnifier inside on the left, and a ✕ that empties it once something is
// typed (Escape empties it too). The page decides what the text searches.
import { Search, X } from 'lucide-vue-next'

defineProps<{ label: string; placeholder: string; clearLabel: string }>()
const typed = defineModel<string>({ required: true })
</script>

<template>
  <div class="relative flex items-center">
    <Search class="pointer-events-none absolute left-3.5 size-4 text-muted" aria-hidden="true" />
    <input
      v-model="typed"
      type="search"
      class="field h-11 w-full pr-10 pl-10 focus:border-brand [&::-webkit-search-cancel-button]:hidden"
      :aria-label="label"
      :placeholder="placeholder"
      enterkeyhint="search"
      data-test="search"
      @keydown.esc="typed = ''"
    />
    <button
      v-if="typed"
      type="button"
      class="absolute right-2 grid size-7 place-items-center rounded-lg text-muted hover:bg-sunk hover:text-ink"
      :aria-label="clearLabel"
      @click="typed = ''"
    >
      <X class="size-4" aria-hidden="true" />
    </button>
  </div>
</template>
