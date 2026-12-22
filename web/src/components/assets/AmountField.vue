<script setup lang="ts">
// An amount in a holding's unit (boards AsetAdd, AsetDrawerEdit): its label, the field with
// the currency's symbol before it or "gram" after it, a note under it, and what's wrong with
// it. The text stays as typed; lib/holdingUnits.ts reads it into minor units on saving.
import { computed } from 'vue'
import { unitOf } from '@/lib/holdingUnits'
import FieldProblem from '@/components/ui/FieldProblem.vue'

const props = defineProps<{
  label: string
  unit: string
  note?: string
  problem?: string
  disabled?: boolean
  dataTest?: string
}>()
const text = defineModel<string>({ required: true })
const unitLook = computed(() => unitOf(props.unit))
</script>

<template>
  <label class="flex flex-col gap-1.5">
    <span class="field-label">{{ label }}</span>
    <span
      class="field flex h-[46px] items-center gap-2 bg-page focus-within:border-2 focus-within:border-brand"
      :class="problem ? 'border-neg!' : ''"
    >
      <span v-if="!unitLook.isMetal" class="text-muted">{{ unitLook.symbol }}</span>
      <input
        v-model="text"
        class="min-w-0 flex-1 bg-transparent font-semibold focus:outline-none"
        inputmode="decimal"
        :disabled="disabled"
        :aria-invalid="problem ? true : undefined"
        :data-test="dataTest"
      />
      <span v-if="unitLook.isMetal" class="text-sm font-semibold text-muted">{{ $t('assets.gram') }}</span>
    </span>
    <span v-if="note" class="text-[12.5px] leading-[1.4] font-medium text-muted">{{ note }}</span>
    <FieldProblem v-if="problem" :text="problem" />
  </label>
</template>
