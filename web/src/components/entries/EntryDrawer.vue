<script setup lang="ts">
// "Ubah catatan": a saved entry's name, amount, date, kind and category, its receipts, and
// deleting it (asked once more in the inline confirm box, since it can't be undone). A
// 440px panel from the right on a desktop, a sheet from 94px down on a phone (D32; board
// EntryDrawer).
import { Check, Trash2, X } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayAndTime } from '@/lib/month'
import { changeEntry, deleteEntry } from '@/lib/entries'
import { failureMessage } from '@/lib/failure'
import { changesFrom, editedFrom, type EditedEntry } from '@/lib/entryForm'
import { amountFromInput } from '@/lib/money'
import type { Entry } from '@/lib/types'
import BusyLabel from '@/components/BusyLabel.vue'
import ConfirmBox from '@/components/ConfirmBox.vue'
import OverlayPanel from '@/components/OverlayPanel.vue'
import ReceiptRows from '@/components/receipts/ReceiptRows.vue'
import EntryFields from './EntryFields.vue'
import ProblemNote from '@/components/ProblemNote.vue'

const props = defineProps<{ entry: Entry; businessId: string | null }>()
const emit = defineEmits<{ close: []; changed: [entry?: Entry]; deleted: []; view: [index: number] }>()
const { t, locale } = useI18n()
const edited = ref<EditedEntry>(editedFrom(props.entry))
const isSaving = ref(false)
const isConfirming = ref(false)
const problem = ref('')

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
    <form class="relative flex min-h-full flex-col gap-4 p-5 md:p-6" @submit.prevent="save">
      <span
        class="absolute top-2 left-1/2 h-1 w-10 -translate-x-1/2 rounded-sm bg-(--other) md:hidden"
        aria-hidden="true"
      />
      <div class="flex items-start gap-3">
        <div class="flex min-w-0 flex-1 flex-col gap-0.5">
          <span class="kicker text-plum-ink!">{{ $t('edit.kicker') }}</span>
          <h2 class="m-0 truncate text-2xl leading-tight">{{ entry.transaction_name }}</h2>
          <span v-if="entry.saved_at || entry.edited_at" class="text-[13px] text-muted" data-test="entry-times">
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
          class="grid size-11 shrink-0 place-items-center rounded-full bg-sunk text-ink"
          :aria-label="$t('edit.close')"
          @click="emit('close')"
        >
          <X class="size-5" aria-hidden="true" />
        </button>
      </div>
      <EntryFields v-model="edited" :currency="entry.currency" />
      <ReceiptRows :entry="entry" :business-id="businessId" @view="emit('view', $event)" @changed="emit('changed')" />
      <ProblemNote v-if="problem" :text="problem" />
      <ConfirmBox
        v-if="isConfirming"
        class="mt-auto"
        :message="$t('edit.confirmDelete')"
        :confirm-label="isSaving ? $t('edit.saving') : $t('edit.confirmDeleteButton')"
        :busy="isSaving"
        @confirm="remove"
        @cancel="isConfirming = false"
      />
      <div v-else class="mt-auto flex flex-col gap-2.5">
        <button class="btn btn-primary" :disabled="isSaving" :aria-busy="isSaving" data-test="save-changes">
          <Check class="size-[17px]" aria-hidden="true" />
          <BusyLabel :busy="isSaving" :label="$t('edit.save')" :busy-label="$t('edit.saving')" />
        </button>
        <div class="mt-1 flex items-center justify-between">
          <button
            type="button"
            class="-ml-1 flex h-10 items-center gap-2 px-1 text-[15px] font-semibold text-neg"
            data-test="delete-entry"
            @click="isConfirming = true"
          >
            <Trash2 class="size-4" aria-hidden="true" />{{ $t('edit.delete') }}
          </button>
          <button type="button" class="text-sm font-semibold text-muted" @click="emit('close')">
            {{ $t('edit.cancel') }}
          </button>
        </div>
      </div>
    </form>
  </OverlayPanel>
</template>
