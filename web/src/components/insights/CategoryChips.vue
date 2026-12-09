<script setup lang="ts">
// Every category as a chip, in Ava's order, to hide or show it in the circle and the
// table. An "on" chip has an ink-blue edge; an "off" one goes quiet, its colour faded.
import { lookOf, toggled } from '@/lib/categories'

defineProps<{ categories: string[] }>()
const hidden = defineModel<Set<string>>('hidden', { required: true })
</script>

<template>
  <div class="flex flex-wrap items-center gap-2">
    <span class="mr-1 text-[13px] font-medium text-muted">{{ $t('common.category') }}</span>
    <button
      v-for="label in categories"
      :key="label"
      class="flex h-[34px] items-center gap-[7px] rounded-xl border-[1.5px] px-3 text-[13px] font-semibold transition-colors duration-(--dur-ui)"
      :class="hidden.has(label) ? 'border-line bg-card text-muted' : 'border-brand'"
      :style="hidden.has(label) ? undefined : { background: lookOf(label).tint, color: lookOf(label).ink }"
      :aria-pressed="!hidden.has(label)"
      @click="hidden = toggled(hidden, label)"
    >
      <span
        class="size-[9px] rounded-[3px]"
        :style="{ background: lookOf(label).swatch, opacity: hidden.has(label) ? 0.4 : 1 }"
      />{{ label }}
    </button>
  </div>
</template>
