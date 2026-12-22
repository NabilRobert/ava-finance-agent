<script setup lang="ts">
// An entry's fields in a side panel with one save button: the caller gives the entry, the
// words around it and what saving does, so any page can use it. Proses Yosan uses it for
// the admin's fixes (agreement v4), where the kind can't change and the owner is told.
import { Check, X } from 'lucide-vue-next'
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { changesFrom, editedFrom, type EditableEntry, type EditedEntry } from '@/lib/entryForm'
import { failureMessage } from '@/lib/failure'
import { amountFromInput } from '@/lib/money'
import type { EntryChanges } from '@/lib/types'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import OverlayPanel from '@/components/ui/OverlayPanel.vue'
import EntryFields from './EntryFields.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'

const props = withDefaults(
  defineProps<{
    entry: EditableEntry
    kicker: string
    title: string
    note?: string // a line above the button, e.g. who will be told
    saveLabel: string
    canChangeKind?: boolean
    save: (changes: EntryChanges) => Promise<void>
  }>(),
  { note: '', canChangeKind: true },
)
const emit = defineEmits<{ close: [] }>()
const { t } = useI18n()
const edited = ref<EditedEntry>(editedFrom(props.entry))
const isSaving = ref(false)
const problem = ref('')

// Another entry handed in while open starts the form again from it.
watch(
  () => props.entry,
  (entry) => {
    edited.value = editedFrom(entry)
  },
)

async function submit(): Promise<void> {
  const amount = amountFromInput(edited.value.amount, props.entry.currency)
  if (amount === null || !edited.value.name.trim()) {
    problem.value = t('edit.amountProblem')
    return
  }
  isSaving.value = true
  problem.value = ''
  try {
    await props.save(changesFrom(edited.value, amount, props.canChangeKind))
  } catch (error) {
    problem.value = failureMessage(error)
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <OverlayPanel :label="title" width="md:w-[460px]" @close="emit('close')">
    <form class="flex min-h-full flex-col gap-4 p-5 md:p-6" data-test="entry-form-panel" @submit.prevent="submit">
      <div class="flex items-start gap-3">
        <div class="flex min-w-0 flex-1 flex-col gap-0.5">
          <span class="kicker">{{ kicker }}</span>
          <span class="truncate text-[26px] font-semibold">{{ title }}</span>
        </div>
        <button
          type="button"
          class="-mt-1.5 -mr-2.5 grid size-11 shrink-0 place-items-center rounded-xl text-muted hover:bg-sunk"
          :aria-label="$t('edit.close')"
          @click="emit('close')"
        >
          <X class="size-5" aria-hidden="true" />
        </button>
      </div>
      <EntryFields v-model="edited" :currency="entry.currency" :can-change-kind="canChangeKind" />
      <ProblemNote v-if="problem" :text="problem" />
      <div class="mt-auto flex flex-col gap-2.5">
        <p v-if="note" class="m-0 text-sm text-muted">{{ note }}</p>
        <button class="btn btn-primary h-12" :disabled="isSaving" :aria-busy="isSaving" data-test="save-entry-form">
          <Check class="size-[17px]" aria-hidden="true" />
          <BusyLabel :busy="isSaving" :label="saveLabel" :busy-label="$t('edit.saving')" />
        </button>
        <button type="button" class="text-sm text-muted" @click="emit('close')">{{ $t('edit.cancel') }}</button>
      </div>
    </form>
  </OverlayPanel>
</template>
