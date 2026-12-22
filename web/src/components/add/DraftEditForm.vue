<script setup lang="ts">
// The draft's ✏️ form: its name, amount, day and time, before it's saved. "Use" doesn't
// save: the card shows the changed draft and asks again (draft_changes.py), so every entry
// is confirmed as it will be kept. Only the fields the person changed are sent.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { MAX_NAME_LENGTH } from '@/lib/entryForm'
import { AMOUNT_EXAMPLES, AMOUNT_HINT_KEYS, amountFromInput, currencySymbol, knownCurrency } from '@/lib/money'
import type { Draft, DraftChanges } from '@/lib/types'

const props = defineProps<{ draft: Draft }>()
const emit = defineEmits<{ change: [changes: DraftChanges]; problem: [text: string] }>()
const { t } = useI18n()

const name = ref(props.draft.transaction_name ?? '')
const amount = ref('')
const day = ref(props.draft.occurred_on ?? '')
const clock = ref(props.draft.occurred_time ?? '')
const currency = computed(() => knownCurrency(props.draft.currency))

function changedAmount(): number | undefined | null {
  if (!amount.value.trim()) return undefined
  return amountFromInput(amount.value, currency.value)
}

function use(): void {
  const amountMinor = changedAmount()
  if (amountMinor === null) {
    emit('problem', t(AMOUNT_HINT_KEYS[currency.value]))
    return
  }
  const changes: DraftChanges = {}
  if (name.value.trim() && name.value.trim() !== props.draft.transaction_name)
    changes.transaction_name = name.value.trim()
  if (amountMinor !== undefined) changes.amount_minor = amountMinor
  if (day.value && day.value !== props.draft.occurred_on) changes.occurred_on = day.value
  if (clock.value && clock.value !== props.draft.occurred_time) changes.occurred_time = clock.value
  emit('change', changes)
}
</script>

<template>
  <form class="grid grid-cols-2 gap-2.5" data-test="draft-edit" @submit.prevent="use">
    <label class="col-span-2 flex flex-col gap-1">
      <span class="text-sm text-muted">{{ $t('common.name') }}</span>
      <input v-model="name" class="field h-[46px]" :maxlength="MAX_NAME_LENGTH" data-test="draft-name" />
    </label>
    <label class="col-span-2 flex flex-col gap-1">
      <span class="text-sm text-muted">{{ $t('draft.rightAmount') }}</span>
      <span class="flex h-[46px] items-center gap-2 rounded-xl border-2 border-brand-ink bg-card px-3 text-[17px]">
        <span class="text-muted">{{ currencySymbol(currency) }}</span>
        <input
          v-model="amount"
          class="min-w-0 flex-1 bg-transparent focus:outline-none"
          inputmode="numeric"
          :placeholder="AMOUNT_EXAMPLES[currency]"
          data-test="corrected-amount"
        />
      </span>
    </label>
    <label class="flex flex-col gap-1">
      <span class="text-sm text-muted">{{ $t('common.date') }}</span>
      <input v-model="day" type="date" class="field h-[46px]" data-test="draft-date" />
    </label>
    <label class="flex flex-col gap-1">
      <span class="text-sm text-muted">{{ $t('common.time') }}</span>
      <input v-model="clock" type="time" class="field h-[46px]" data-test="draft-time" />
    </label>
    <button class="btn btn-primary col-span-2 h-[46px]">{{ $t('draft.use') }}</button>
  </form>
</template>
