<script setup lang="ts" generic="T extends string">
// A column header that filters by a checklist of the column's values (HeaderPopover holds
// the header and its panel). Several can be ticked; none ticked lets everything through.
// While some are ticked the funnel turns brand-coloured with their count.
import { Check, ListFilter } from 'lucide-vue-next'
import { computed } from 'vue'
import type { ColumnOption } from '@/lib/columnFilters'
import HeaderPopover from './HeaderPopover.vue'

defineProps<{ column: string; label: string; options: ColumnOption<T>[]; clearLabel: string }>()
const ticked = defineModel<T[]>({ required: true })
const isActive = computed(() => ticked.value.length > 0)

function toggle(value: T): void {
  ticked.value = ticked.value.includes(value) ? ticked.value.filter((each) => each !== value) : [...ticked.value, value]
}
</script>

<template>
  <HeaderPopover
    :column="column"
    :label="label"
    :icon="ListFilter"
    :is-active="isActive"
    :badge="isActive ? String(ticked.length) : undefined"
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
  </HeaderPopover>
</template>
