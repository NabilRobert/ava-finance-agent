<script setup lang="ts">
// The text of a report, with its label, a hint, and a count against the limit as the
// person types; past the limit the count turns into the warning. Shared by the
// "Laporkan / Usulkan" form (D98) and the code email's report page (D97). The parent
// decides what the limit blocks.
import { computed } from 'vue'

const props = defineProps<{ label: string; placeholder: string; limit: number }>()
const text = defineModel<string>({ required: true })

const length = computed(() => text.value.trim().length)
const isTooLong = computed(() => length.value > props.limit)
</script>

<template>
  <label class="flex flex-col gap-1.5">
    <span class="text-[15px] font-semibold">{{ label }}</span>
    <textarea
      v-model="text"
      rows="5"
      class="field min-h-32 resize-y py-3 leading-normal"
      :placeholder="placeholder"
      :aria-invalid="isTooLong"
      data-test="report-text"
    />
    <span
      class="self-end text-[13px]"
      :class="isTooLong ? 'font-semibold text-neg' : 'text-muted'"
      data-test="report-count"
    >
      {{ isTooLong ? $t('reports.tooLong', { limit }) : $t('reports.count', { n: length, limit }) }}
    </span>
  </label>
</template>
