<script setup lang="ts">
// The top of a phone's bottom sheet (boards Kategori, ScopeSwitch): the grab handle, the
// sheet's title in the display face, and a round close button.
import { X } from 'lucide-vue-next'

defineProps<{ title: string }>()
const emit = defineEmits<{ close: [] }>()
</script>

<template>
  <div class="flex flex-col gap-3.5">
    <span class="h-1 w-10 self-center rounded-sm bg-(--other)" aria-hidden="true" />
    <div class="flex items-center justify-between gap-3">
      <h2 class="m-0 text-[22px]">{{ title }}</h2>
      <button
        type="button"
        class="grid size-10 shrink-0 place-items-center rounded-full bg-sunk text-ink"
        :aria-label="$t('edit.close')"
        data-test="sheet-close"
        @click="emit('close')"
      >
        <X class="size-[18px]" aria-hidden="true" />
      </button>
    </div>
  </div>
</template>
