<script setup lang="ts">
// A bold line with a chevron that folds a part of the page open and shut (the sign-in page's
// chat steps). The parent keeps the folded part in the page with v-show, never v-if, under the
// id it gives here, so aria-controls always names something.
import { ChevronDown } from 'lucide-vue-next'

defineProps<{ label: string; controls: string }>()
const isOpen = defineModel<boolean>({ required: true })
</script>

<template>
  <button
    type="button"
    class="flex w-fit items-center gap-1.5 text-left text-[15px] font-bold"
    :aria-expanded="isOpen"
    :aria-controls="controls"
    @click="isOpen = !isOpen"
  >
    {{ label }}
    <ChevronDown
      class="size-4 shrink-0 transition-transform motion-reduce:transition-none"
      :class="{ 'rotate-180': isOpen }"
      aria-hidden="true"
    />
  </button>
</template>
