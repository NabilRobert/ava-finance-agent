<script setup lang="ts">
// Every category as a chip, in Ava's order, to hide or show it in the circle and the
// table. An "on" chip has an ink-blue edge; an "off" one goes quiet, its colour faded.
import { colorOf } from '@/lib/categories'

defineProps<{ categories: string[] }>()
const hidden = defineModel<Set<string>>('hidden', { required: true })

function toggle(label: string): void {
  const next = new Set(hidden.value)
  if (next.has(label)) next.delete(label)
  else next.add(label)
  hidden.value = next
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-2">
    <span class="mr-1 text-sm text-muted">{{ $t('common.category') }}</span>
    <button
      v-for="label in categories"
      :key="label"
      class="flex h-[34px] items-center gap-[7px] rounded-xs border bg-card px-3 text-sm transition-colors duration-(--dur-ui) hover:border-brand-ink"
      :class="hidden.has(label) ? 'border-line text-muted' : 'border-brand-ink text-ink'"
      :aria-pressed="!hidden.has(label)"
      @click="toggle(label)"
    >
      <span
        class="size-[9px] rounded-xs"
        :style="{ background: colorOf(label), opacity: hidden.has(label) ? 0.3 : 1 }"
      />{{ label }}
    </button>
  </div>
</template>
