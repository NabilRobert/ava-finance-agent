<script setup lang="ts">
// Adding by the form: name, amount, date and time, category and direction typed exactly,
// plus an optional receipt. The date and time start at the moment the form opened, and
// "Pakai waktu sekarang" sets them to this moment again. It still becomes a draft first, saved only on Save (D20). The draft
// route takes no category, so a picked one rides along to the draft's Save (D31).
import QuickAddCategory from '@/components/categories/QuickAddCategory.vue'
import { ChevronDown } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { postJson } from '@/lib/api'
import { categoriesFor } from '@/lib/categories'
import { failureMessage, isSensitiveRefusal } from '@/lib/failure'
import {
  AMOUNT_EXAMPLES,
  amountFromInput,
  CURRENCIES,
  currencySymbol,
  DEFAULT_CURRENCY,
  type Currency,
} from '@/lib/money'
import { localClock, localIsoDate } from '@/lib/month'
import { session } from '@/lib/session'
import type { Draft, Entry } from '@/lib/types'
import CategoryIcon from '@/components/categories/CategoryIcon.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import ReceiptDrop from './ReceiptDrop.vue'

const props = defineProps<{ businessId: string | null }>()
const emit = defineEmits<{ answer: [draft: Draft, category: string]; problem: [message: string] }>()
const files = defineModel<File[]>('files', { default: () => [] })
const { t } = useI18n()
const name = ref('')
const amount = ref('')
const date = ref(localIsoDate())
const time = ref(localClock())
const direction = ref<Entry['direction']>('spending')
const category = ref('') // '' lets Ava pick, as it does for a message
// A person's own notes may be in yen (D39); a business's stay rupiah.
const currency = ref<Currency>(props.businessId ? DEFAULT_CURRENCY : (session.me?.home_currency ?? DEFAULT_CURRENCY))
watch(
  () => props.businessId,
  (businessId) => (currency.value = businessId ? DEFAULT_CURRENCY : (session.me?.home_currency ?? DEFAULT_CURRENCY)),
)
const directions = computed(() => [
  { value: 'spending' as const, label: t('common.spending') },
  { value: 'income' as const, label: t('common.income') },
])
const categories = computed(() => categoriesFor(direction.value))
watch(direction, () => (category.value = ''))

function useNow(): void {
  const now = new Date()
  date.value = localIsoDate(now)
  time.value = localClock(now)
}

async function submit(): Promise<void> {
  const amountMinor = amountFromInput(amount.value, currency.value)
  if (!name.value.trim() || amountMinor === null) {
    emit('problem', t('add.nameAndAmount'))
    return
  }
  const body = {
    transaction_name: name.value.trim(),
    amount_minor: amountMinor,
    direction: direction.value,
    occurred_on: date.value,
    occurred_time: time.value || undefined, // empty: Yosan uses the moment it's drafted
    business_id: props.businessId,
    currency: currency.value,
  }
  try {
    emit('answer', await postJson<Draft>('/api/entries/drafts/form', body), category.value)
    name.value = ''
    amount.value = ''
  } catch (error) {
    // A card number in the name is refused as the request comes in, a 422 (bug 124): it is
    // the same "no draft" answer a message gets, so the page shows it the same way.
    if (isSensitiveRefusal(error)) emit('answer', { status: 'sensitive_number' }, category.value)
    else emit('problem', failureMessage(error))
  }
}
</script>

<template>
  <form class="grid grid-cols-2 gap-3" @submit.prevent="submit">
    <div class="col-span-2">
      <SegmentedControl v-model="direction" :options="directions" :label="$t('entries.direction')" stretch />
    </div>
    <label class="col-span-2 flex flex-col gap-1.5 md:col-span-1">
      <span class="field-label">{{ $t('common.name') }}</span>
      <input v-model="name" :placeholder="$t('add.namePlaceholder')" class="field h-[46px] bg-page max-md:h-12" />
    </label>
    <label class="flex flex-col gap-1.5">
      <span class="field-label">{{ $t('common.amount') }}</span>
      <span class="field flex h-[46px] items-center gap-2 bg-page focus-within:border-brand max-md:h-12">
        <select
          v-if="!businessId"
          v-model="currency"
          class="appearance-none bg-transparent text-muted focus:outline-none"
          :aria-label="$t('add.currency')"
          data-test="currency"
        >
          <option v-for="each in CURRENCIES" :key="each" :value="each">{{ currencySymbol(each) }}</option>
        </select>
        <span v-else class="text-muted">{{ currencySymbol(currency) }}</span>
        <input
          v-model="amount"
          class="min-w-0 flex-1 bg-transparent focus:outline-none"
          inputmode="numeric"
          :placeholder="AMOUNT_EXAMPLES[currency]"
        />
      </span>
    </label>
    <div class="col-span-2 flex flex-col gap-1.5 md:col-span-1">
      <span class="grid grid-cols-[minmax(0,1fr)_minmax(0,0.7fr)] gap-2">
        <label class="flex flex-col gap-1.5">
          <span class="field-label">{{ $t('common.date') }}</span>
          <input v-model="date" type="date" class="field h-[46px] min-w-0 bg-page max-md:h-12" data-test="add-date" />
        </label>
        <label class="flex flex-col gap-1.5">
          <span class="field-label">{{ $t('common.time') }}</span>
          <input v-model="time" type="time" class="field h-[46px] bg-page max-md:h-12" data-test="add-time" />
        </label>
      </span>
      <button
        type="button"
        class="w-fit text-sm font-semibold text-plum-ink hover:text-ink"
        data-test="use-now"
        @click="useNow"
      >
        {{ $t('common.useNow') }}
      </button>
    </div>
    <label class="col-span-2 flex flex-col gap-1.5 max-md:order-2 md:col-span-1">
      <span class="field-label">{{ $t('common.category') }}</span>
      <span
        class="field relative flex h-[46px] items-center gap-2.5 bg-page pl-2 focus-within:border-brand max-md:h-12"
      >
        <CategoryIcon :category="category || null" size="sm" />
        <select v-model="category" class="min-w-0 flex-1 appearance-none bg-transparent focus:outline-none">
          <option value="">{{ $t('add.letAvaPick') }}</option>
          <option v-for="choice in categories" :key="choice" :value="choice">{{ choice }}</option>
        </select>
        <ChevronDown class="pointer-events-none size-4 text-muted" aria-hidden="true" />
      </span>
    </label>
    <QuickAddCategory
      class="col-span-2 max-md:order-2"
      :direction="direction"
      :business-id="businessId"
      @added="category = $event"
    />
    <div class="col-span-2 grid gap-3 max-md:order-3 md:grid-cols-[minmax(0,1fr)_auto]">
      <ReceiptDrop v-model="files" />
      <button class="btn max-md:btn-primary max-md:h-[50px] md:btn-quiet md:h-[60px]">{{ $t('add.makeDraft') }}</button>
    </div>
  </form>
</template>
