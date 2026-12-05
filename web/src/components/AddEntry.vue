<script setup lang="ts">
// Adding an entry: by message ("kopi 35rb", read by Ava's rules) or by the form
// (typed exactly). Either way it becomes a draft, saved only on ✅ (D20).
import { ref } from 'vue'
import { failureMessage, postJson } from '@/lib/api'
import { rupiahFromInput } from '@/lib/money'
import type { Draft, SavedEntry } from '@/lib/types'
import DraftCard from './DraftCard.vue'

const WHY_NOT_A_DRAFT: Record<string, string> = {
  not_an_entry: "That doesn't look like an entry. To ask Ava something, use Ask.",
  sensitive_number: 'That looks like a card or account number, so nothing was saved. Leave it out and try again.',
  unreadable: 'Ava couldn\'t read an amount it was sure of. Try "kopi 35rb".',
}

const props = defineProps<{ businessId: string | null }>()
const emit = defineEmits<{ saved: [entry: SavedEntry] }>()
const message = ref('')
const draft = ref<Draft | null>(null)
const note = ref('')
const form = ref({ name: '', amount: '', date: new Date().toISOString().slice(0, 10), direction: 'spending' })

function show(answer: Draft): void {
  if (answer.status === 'draft' || answer.status === 'choose_amount') {
    draft.value = answer
    note.value = ''
    return
  }
  note.value = WHY_NOT_A_DRAFT[answer.status] ?? "Ava didn't save that."
}

async function fromMessage(): Promise<void> {
  try {
    show(await postJson<Draft>('/api/entries/drafts', { text: message.value, business_id: props.businessId }))
    message.value = ''
  } catch (error) {
    note.value = failureMessage(error)
  }
}

async function fromForm(): Promise<void> {
  const amount = rupiahFromInput(form.value.amount)
  if (!form.value.name.trim() || amount === null) {
    note.value = 'Give the entry a name and an amount in rupiah.'
    return
  }
  const body = {
    transaction_name: form.value.name.trim(),
    amount_minor: amount,
    direction: form.value.direction,
    occurred_on: form.value.date,
    business_id: props.businessId,
  }
  show(await postJson<Draft>('/api/entries/drafts/form', body))
}

function saved(entry: SavedEntry): void {
  draft.value = null
  form.value = { ...form.value, name: '', amount: '' }
  note.value = `Saved: ${entry.transaction_name}.`
  emit('saved', entry)
}
</script>

<template>
  <section class="space-y-4">
    <form class="flex gap-2" @submit.prevent="fromMessage">
      <input v-model="message" class="field flex-1" placeholder="kopi 35rb" aria-label="Write an entry" required />
      <button class="btn btn-primary">Add</button>
    </form>
    <details class="rounded-2xl border border-line p-4">
      <summary class="cursor-pointer text-muted">Or fill in the form</summary>
      <form class="mt-3 grid gap-2 sm:grid-cols-2" @submit.prevent="fromForm">
        <input v-model="form.name" class="field sm:col-span-2" placeholder="Name" aria-label="Name" />
        <input v-model="form.amount" class="field" placeholder="35000" aria-label="Amount" />
        <input v-model="form.date" type="date" class="field" aria-label="Date" />
        <select v-model="form.direction" class="field sm:col-span-2" aria-label="Spending or income">
          <option value="spending">Spending</option>
          <option value="income">Income</option>
        </select>
        <button class="btn btn-primary sm:col-span-2">Add from the form</button>
      </form>
    </details>
    <DraftCard
      v-if="draft"
      :key="draft.draft_id"
      :draft="draft"
      :business-id="businessId"
      @saved="saved"
      @closed="draft = null"
    />
    <p v-if="note" class="text-muted" data-test="note">{{ note }}</p>
  </section>
</template>
