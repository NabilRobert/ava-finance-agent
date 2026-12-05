<script setup lang="ts">
// A draft entry, saved only when the person says so (D20): Save, change the amount
// first, or don't save. An unclear amount offers the readings to choose from, and the
// category can be moved to another; Ava remembers that move for next time (D31).
import { ArrowDownLeft, ArrowUpRight, Check, Pencil } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError, deleteJson, postJson } from '@/lib/api'
import { colorOf } from '@/lib/categories'
import { formatMoney, rupiahFromInput } from '@/lib/money'
import { shortDate } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import type { Draft, SavedEntry } from '@/lib/types'
import BusyLabel from './BusyLabel.vue'

const props = defineProps<{ draft: Draft; businessId: string | null }>()
const emit = defineEmits<{ saved: [entry: SavedEntry]; closed: [] }>()
const { t, locale } = useI18n()
const isEditing = ref(false)
const category = ref(props.draft.category ?? '')
const correctedAmount = ref('')
const problem = ref('')
const isSaving = ref(false)

async function save(amountMinor?: number): Promise<void> {
  problem.value = ''
  isSaving.value = true
  try {
    const changedCategory = category.value && category.value !== props.draft.category ? category.value : undefined
    const body = { amount_minor: amountMinor, category: changedCategory, business_id: props.businessId }
    emit('saved', await postJson<SavedEntry>(`/api/entries/drafts/${props.draft.draft_id}/confirm`, body))
  } catch (error) {
    problem.value = error instanceof ApiError && error.status === 404 ? t('draft.gone') : t('draft.notSaved')
  } finally {
    isSaving.value = false
  }
}

function saveCorrected(): void {
  const amount = rupiahFromInput(correctedAmount.value)
  if (amount === null) {
    problem.value = t('draft.amountHint')
    return
  }
  void save(amount)
}

async function discard(): Promise<void> {
  await deleteJson(`/api/entries/drafts/${props.draft.draft_id}`, { business_id: props.businessId })
  emit('closed')
}
</script>

<template>
  <section
    class="flex flex-col gap-3.5 rounded-xs border border-line bg-card p-5 shadow-[0_6px_20px_rgb(6_24_32/0.08)] motion-safe:animate-[ink-in_520ms_var(--ease-pen)]"
    data-test="draft"
  >
    <span class="kicker">{{ $t('draft.kicker') }}</span>
    <div class="flex flex-col gap-1">
      <span class="flex items-center gap-2 text-[15px] text-muted">
        <span
          class="grid size-[22px] place-items-center rounded-full text-[#0d2b38]"
          :class="draft.direction === 'income' ? 'bg-mint' : 'bg-blush'"
        >
          <ArrowDownLeft v-if="draft.direction === 'income'" class="size-3.5" aria-hidden="true" />
          <ArrowUpRight v-else class="size-3.5" aria-hidden="true" />
        </span>
        {{ draft.direction === 'income' ? $t('common.income') : $t('common.spending') }}
      </span>
      <span class="text-2xl font-semibold">{{ draft.transaction_name }}</span>
      <span v-if="draft.amount_minor != null" class="text-[38px] leading-tight font-semibold tracking-[-0.01em]">
        {{ formatMoney(draft.amount_minor, draft.currency ?? 'IDR') }}
      </span>
      <span v-else class="text-[17px]">{{ $t('draft.choose', { name: draft.transaction_name }) }}</span>
      <span class="flex flex-wrap items-center gap-2 text-[15px] text-muted">
        <label v-if="draft.category_choices?.length" class="flex items-center gap-1.5">
          <span class="size-2 rounded-xs" :style="{ background: colorOf(category || null) }" />
          <select
            v-model="category"
            class="bg-transparent text-ink underline decoration-dashed underline-offset-4"
            :aria-label="$t('common.category')"
            data-test="category"
          >
            <option v-for="choice in draft.category_choices" :key="choice" :value="choice">{{ choice }}</option>
          </select>
        </label>
        <span v-else-if="draft.category">{{ draft.category }}</span>
        · {{ draft.occurred_on ? shortDate(draft.occurred_on, locale as Lang) : '' }}
      </span>
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <template v-if="draft.amount_minor == null">
        <button v-for="choice in draft.amount_choices ?? []" :key="choice" class="btn btn-quiet" @click="save(choice)">
          {{ formatMoney(choice, draft.currency ?? 'IDR') }}
        </button>
      </template>
      <template v-else>
        <button class="btn btn-primary" data-test="save" :disabled="isSaving" @click="save()">
          <BusyLabel :busy="isSaving" :label="$t('common.save')" :busy-label="$t('loading.saving')">
            <Check class="size-[18px]" aria-hidden="true" />
          </BusyLabel>
        </button>
        <button class="btn btn-quiet" @click="isEditing = !isEditing">
          <Pencil class="size-4" aria-hidden="true" />{{ $t('common.changeAmount') }}
        </button>
      </template>
      <button class="px-2 text-[15px] text-muted hover:text-ink" data-test="discard" @click="discard">
        {{ $t('common.dontSave') }}
      </button>
    </div>
    <form v-if="isEditing" class="flex gap-2" @submit.prevent="saveCorrected">
      <input
        v-model="correctedAmount"
        class="field min-w-0 flex-1"
        placeholder="35000"
        inputmode="numeric"
        :aria-label="$t('draft.rightAmount')"
      />
      <button class="btn btn-primary">{{ $t('common.save') }}</button>
    </form>
    <p v-if="problem" class="m-0 text-neg" role="alert">{{ problem }}</p>
  </section>
</template>
