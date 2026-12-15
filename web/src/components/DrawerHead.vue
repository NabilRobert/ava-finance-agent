<script setup lang="ts">
// The top of a drawer or tall sheet (boards EntryDrawer, AsetAdd, AsetDrawer): a phone's grab
// handle, a kicker over the title in the display face, a quieter line under it (the slot),
// and a round close button. SheetHead is the shorter bottom sheets' version, with no kicker.
import { X } from 'lucide-vue-next'

defineProps<{ kicker: string; title: string }>()
const emit = defineEmits<{ close: [] }>()
</script>

<template>
  <span
    class="absolute top-2 left-1/2 h-1 w-10 -translate-x-1/2 rounded-sm bg-(--other) md:hidden"
    aria-hidden="true"
  />
  <div class="flex items-start gap-3">
    <div class="flex min-w-0 flex-1 flex-col gap-0.5">
      <span class="kicker text-plum-ink!">{{ kicker }}</span>
      <h2 class="m-0 truncate text-2xl leading-tight">{{ title }}</h2>
      <slot />
    </div>
    <button
      type="button"
      class="grid size-11 shrink-0 place-items-center rounded-full bg-sunk text-ink"
      :aria-label="$t('edit.close')"
      @click="emit('close')"
    >
      <X class="size-5" aria-hidden="true" />
    </button>
  </div>
</template>
