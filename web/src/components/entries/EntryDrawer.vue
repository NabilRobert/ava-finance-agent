<script setup lang="ts">
// "Ubah catatan": a saved entry's name, amount, date, kind and category, its receipts, and
// deleting it (asked once more, since it can't be undone). From the right on a desktop,
// the whole screen on a phone (D32).
import { Check, Trash2, X } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayAndTime } from '@/lib/month'
import { changeEntry, deleteEntry } from '@/lib/entries'
import { failureMessage } from '@/lib/failure'
import { amountFromInput, formatMoney } from '@/lib/money'
import type { Entry, EntryChanges } from '@/lib/types'
import BusyLabel from '@/components/BusyLabel.vue'
import OverlayPanel from '@/components/OverlayPanel.vue'
import ReceiptRows from '@/components/receipts/ReceiptRows.vue'
import EntryFields, { type EditedEntry } from './EntryFields.vue'

const props = defineProps<{ entry: Entry; businessId: string | null }>()
const emit = defineEmits<{ close: []; changed: [entry?: Entry]; deleted: []; view: [index: number] }>()
const { t, locale } = useI18n()
const edited = ref<EditedEntry>({
  name: props.entry.transaction_name,
  amount: formatMoney(props.entry.amount_minor, props.entry.currency).replace(/^(Rp|¥)\s?/, ''),
  date: props.entry.occurred_on,
  time: props.entry.occurred_time ?? '',
  direction: props.entry.direction,
  category: props.entry.category ?? '',
})
const isSaving = ref(false)
const isConfirming = ref(false)
const problem = ref('')

function changesFrom(form: EditedEntry, amount: number): EntryChanges {
  const changes: EntryChanges = {
    transaction_name: form.name.trim(),
    amount_minor: amount,
    occurred_on: form.date,
    direction: form.direction,
  }
  if (form.category) changes.category = form.category
  if (form.time) changes.occurred_time = form.time
  return changes
}

async function run(work: () => Promise<void>): Promise<void> {
  isSaving.value = true
  problem.value = ''
  try {
    await work()
  } catch (error) {
    problem.value = failureMessage(error)
  } finally {
    isSaving.value = false
  }
}

async function save(): Promise<void> {
  const amount = amountFromInput(edited.value.amount, props.entry.currency)
  if (amount === null || !edited.value.name.trim()) {
    problem.value = t('edit.amountProblem')
    return
  }
  await run(async () => {
    emit('changed', await changeEntry(props.entry.entry_id, changesFrom(edited.value, amount), props.businessId))
  })
}

async function remove(): Promise<void> {
  await run(async () => {
    await deleteEntry(props.entry.entry_id, props.businessId)
    emit('deleted')
  })
}
</script>

<template>
  <OverlayPanel :label="$t('edit.open', { name: entry.transaction_name })" @close="emit('close')">
    <form class="flex min-h-full flex-col gap-4 p-5 md:p-6" @submit.prevent="save">
      <div class="flex items-start gap-3">
        <div class="flex min-w-0 flex-1 flex-col gap-0.5">
          <span class="kicker">{{ $t('edit.kicker') }}</span>
          <span class="truncate text-[26px] font-semibold">{{ entry.transaction_name }}</span>
          <span v-if="entry.saved_at || entry.edited_at" class="text-sm text-muted" data-test="entry-times">
            <template v-if="entry.saved_at">{{
              $t('edit.savedAt', { when: dayAndTime(entry.saved_at, locale) })
            }}</template>
            <template v-if="entry.saved_at && entry.edited_at"> · </template>
            <template v-if="entry.edited_at">{{
              $t('edit.editedAt', { when: dayAndTime(entry.edited_at, locale) })
            }}</template>
          </span>
        </div>
        <button
          type="button"
          class="-mt-1.5 -mr-2.5 grid size-11 shrink-0 place-items-center rounded-xs text-muted hover:bg-sunk"
          :aria-label="$t('edit.close')"
          @click="emit('close')"
        >
          <X class="size-5" aria-hidden="true" />
        </button>
      </div>
      <EntryFields v-model="edited" />
      <ReceiptRows :entry="entry" :business-id="businessId" @view="emit('view', $event)" @changed="emit('changed')" />
      <p v-if="problem" class="m-0 text-sm text-neg" role="alert">{{ problem }}</p>
      <div
        v-if="isConfirming"
        class="mt-auto flex flex-col gap-3 rounded-xs border-l-[3px] border-neg bg-sunk p-4"
        role="alertdialog"
        :aria-label="$t('edit.delete')"
      >
        <span class="text-[15px] leading-normal">{{ $t('edit.confirmDelete') }}</span>
        <div class="flex gap-2">
          <button
            type="button"
            class="btn btn-danger"
            :disabled="isSaving"
            :aria-busy="isSaving"
            data-test="confirm-delete"
            @click="remove"
          >
            <BusyLabel :busy="isSaving" :label="$t('edit.confirmDeleteButton')" :busy-label="$t('edit.saving')" />
          </button>
          <button type="button" class="btn btn-quiet" @click="isConfirming = false">{{ $t('edit.cancel') }}</button>
        </div>
      </div>
      <div v-else class="mt-auto flex flex-col gap-2.5">
        <button class="btn btn-primary h-12" :disabled="isSaving" :aria-busy="isSaving" data-test="save-changes">
          <Check class="size-[17px]" aria-hidden="true" />
          <BusyLabel :busy="isSaving" :label="$t('edit.save')" :busy-label="$t('edit.saving')" />
        </button>
        <div class="flex items-center justify-between">
          <button
            type="button"
            class="btn btn-quiet -ml-2.5 h-10 border-transparent bg-transparent px-2.5 text-[15px] text-neg"
            data-test="delete-entry"
            @click="isConfirming = true"
          >
            <Trash2 class="size-[15px]" aria-hidden="true" />{{ $t('edit.delete') }}
          </button>
          <button type="button" class="text-sm text-muted" @click="emit('close')">{{ $t('edit.cancel') }}</button>
        </div>
      </div>
    </form>
  </OverlayPanel>
</template>
