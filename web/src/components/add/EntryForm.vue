<script setup lang="ts">
// Adding by the form: name, amount, date and direction typed exactly, plus an optional
// receipt. It still becomes a draft first, saved only on Save (D20).
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import { rupiahFromInput } from '@/lib/money'
import type { Draft, Entry } from '@/lib/types'
import SegmentedControl from '@/components/SegmentedControl.vue'
import ReceiptDrop from './ReceiptDrop.vue'

const props = defineProps<{ businessId: string | null }>()
const emit = defineEmits<{ answer: [draft: Draft]; problem: [message: string] }>()
const file = defineModel<File | null>('file', { default: null })
const { t } = useI18n()
const name = ref('')
const amount = ref('')
const date = ref(new Date().toISOString().slice(0, 10))
const direction = ref<Entry['direction']>('spending')
const directions = computed(() => [
  { value: 'spending' as const, label: t('common.spending') },
  { value: 'income' as const, label: t('common.income') },
])

async function submit(): Promise<void> {
  const amountMinor = rupiahFromInput(amount.value)
  if (!name.value.trim() || amountMinor === null) {
    emit('problem', t('add.nameAndAmount'))
    return
  }
  const body = {
    transaction_name: name.value.trim(),
    amount_minor: amountMinor,
    direction: direction.value,
    occurred_on: date.value,
    business_id: props.businessId,
  }
  try {
    emit('answer', await postJson<Draft>('/api/entries/drafts/form', body))
    name.value = ''
    amount.value = ''
  } catch (error) {
    emit('problem', failureMessage(error))
  }
}
</script>

<template>
  <form class="grid gap-3 sm:grid-cols-2" @submit.prevent="submit">
    <label class="flex flex-col gap-1.5">
      <span class="text-sm text-muted">{{ $t('common.name') }}</span>
      <input v-model="name" class="field" />
    </label>
    <label class="flex flex-col gap-1.5">
      <span class="text-sm text-muted">{{ $t('common.amount') }}</span>
      <span class="field flex items-center gap-2 focus-within:border-brand-ink">
        <span class="text-muted">Rp</span>
        <input
          v-model="amount"
          class="min-w-0 flex-1 bg-transparent focus:outline-none"
          inputmode="numeric"
          placeholder="25.000"
        />
      </span>
    </label>
    <label class="flex flex-col gap-1.5">
      <span class="text-sm text-muted">{{ $t('common.date') }}</span>
      <input v-model="date" type="date" class="field" />
    </label>
    <div class="flex flex-col justify-end">
      <SegmentedControl v-model="direction" :options="directions" :label="$t('entries.direction')" stretch />
    </div>
    <div class="grid gap-3 sm:col-span-2 sm:grid-cols-[minmax(0,1fr)_auto]">
      <ReceiptDrop v-model="file" />
      <button class="btn btn-quiet sm:h-[60px]">{{ $t('add.makeDraft') }}</button>
    </div>
  </form>
</template>
