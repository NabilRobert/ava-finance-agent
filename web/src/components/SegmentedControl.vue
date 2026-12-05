<script setup lang="ts" generic="T extends string | number">
// A row of choices where one is on: periods, spending or income, light or dark.
defineProps<{ options: { value: T; label: string }[]; label: string; stretch?: boolean }>()
const model = defineModel<T>({ required: true })
</script>

<template>
  <div
    class="flex shrink-0 rounded-xs border border-line bg-card p-[3px] text-[15px]"
    :class="stretch ? 'w-full' : ''"
    role="radiogroup"
    :aria-label="label"
  >
    <button
      v-for="option in options"
      :key="String(option.value)"
      role="radio"
      :aria-checked="model === option.value"
      class="flex h-[34px] items-center justify-center rounded-xs px-3.5 whitespace-nowrap transition-colors duration-150"
      :class="[
        model === option.value ? 'bg-brand font-semibold text-white' : 'text-ink hover:bg-sunk',
        stretch ? 'flex-1' : '',
      ]"
      @click="model = option.value"
    >
      {{ option.label }}
    </button>
  </div>
</template>
