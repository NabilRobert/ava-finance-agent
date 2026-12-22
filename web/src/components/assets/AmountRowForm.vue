<script setup lang="ts">
// One dated amount being written (board AsetDrawerEdit): a heading ("Memperbaiki salah
// ketik" or "Jumlah baru"), the day and the amount side by side, a note on what it changes,
// and Simpan or Batal. The day keeps between the holding's first day and today, as Yosan
// asks (minDay, maxDay). The parent reads and sends it.
import AmountField from './AmountField.vue'
import FieldProblem from '@/components/ui/FieldProblem.vue'

export interface AmountDraft {
  day: string
  amount: string
}

defineProps<{
  title: string
  note: string
  unit: string
  busy: boolean
  minDay: string
  maxDay: string
  problem?: string
}>()
const emit = defineEmits<{ save: []; cancel: [] }>()
const draft = defineModel<AmountDraft>({ required: true })
</script>

<template>
  <div class="flex flex-col gap-2.5 rounded-2xl border-[1.5px] border-brand bg-card p-3.5" data-test="amount-form">
    <span class="text-sm font-bold">{{ title }}</span>
    <div class="grid grid-cols-2 gap-2.5">
      <label class="flex min-w-0 flex-col gap-1.5">
        <span class="field-label">{{ $t('common.date') }}</span>
        <input
          v-model="draft.day"
          type="date"
          :min="minDay"
          :max="maxDay"
          class="field h-[46px] min-w-0 bg-page"
          data-test="amount-day"
        />
      </label>
      <AmountField v-model="draft.amount" :label="$t('common.amount')" :unit="unit" data-test="amount-value" />
    </div>
    <span class="text-[12.5px] leading-[1.4] text-muted">{{ note }}</span>
    <FieldProblem v-if="problem" :text="problem" />
    <div class="flex gap-2.5">
      <button
        type="button"
        class="btn btn-sm btn-primary flex-1"
        :disabled="busy"
        :aria-busy="busy"
        data-test="amount-save"
        @click="emit('save')"
      >
        {{ busy ? $t('loading.saving') : $t('common.save') }}
      </button>
      <button type="button" class="btn btn-sm btn-quiet flex-1" @click="emit('cancel')">
        {{ $t('common.cancel') }}
      </button>
    </div>
  </div>
</template>
