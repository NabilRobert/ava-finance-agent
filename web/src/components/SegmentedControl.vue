<script setup lang="ts" generic="T extends string | number">
// A row of choices where one is on: periods, spending or income, light or dark.
// dense: the phone's tighter version (38px tall, 14px text).
import type { Option } from '@/lib/options'
defineProps<{ options: Option<T>[]; label: string; stretch?: boolean; dense?: boolean }>()
const model = defineModel<T>({ required: true })
</script>

<template>
  <div
    class="flex shrink-0 rounded-xs border border-line bg-card"
    :class="[stretch ? 'w-full' : '', dense ? 'p-0.5 text-sm' : 'p-[3px] text-[15px]']"
    role="radiogroup"
    :aria-label="label"
  >
    <button
      v-for="option in options"
      :key="String(option.value)"
      role="radio"
      :aria-checked="model === option.value"
      class="flex items-center justify-center rounded-xs whitespace-nowrap transition-colors duration-(--dur-ui)"
      :class="[
        dense ? 'h-[38px] px-2.5' : 'h-[34px] px-3.5',
        model === option.value ? 'bg-brand font-semibold text-on-brand' : 'text-ink hover:bg-sunk',
        stretch ? 'flex-1' : '',
      ]"
      @click="model = option.value"
    >
      {{ option.label }}
    </button>
  </div>
</template>
