<script setup lang="ts">
// A draft entry, saved only when the person says so (D20): ✅ saves, ✏️ corrects
// the amount first, ✖ drops it. An unclear amount offers the readings to choose from.
import { ref } from 'vue'
import { ApiError, deleteJson, postJson } from '@/lib/api'
import { formatMoney, rupiahFromInput } from '@/lib/money'
import type { Draft, SavedEntry } from '@/lib/types'

const props = defineProps<{ draft: Draft; businessId: string | null }>()
const emit = defineEmits<{ saved: [entry: SavedEntry]; closed: [] }>()
const isEditing = ref(false)
const correctedAmount = ref('')
const problem = ref('')

async function save(amountMinor?: number): Promise<void> {
  problem.value = ''
  try {
    const body = { amount_minor: amountMinor, business_id: props.businessId }
    const saved = await postJson<SavedEntry>(`/api/entries/drafts/${props.draft.draft_id}/confirm`, body)
    emit('saved', saved)
  } catch (error) {
    problem.value =
      error instanceof ApiError && error.status === 404 ? 'That draft is gone. Write it again?' : "Couldn't save that."
  }
}

function saveCorrected(): void {
  const amount = rupiahFromInput(correctedAmount.value)
  if (amount === null) {
    problem.value = 'Write the amount in rupiah, for example 35000.'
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
  <div class="space-y-2 rounded border border-stone-300 bg-white p-3" data-test="draft">
    <p v-if="draft.amount_minor != null">
      {{ draft.direction === 'income' ? 'Income' : 'Spent' }}: {{ draft.transaction_name }},
      <strong>{{ formatMoney(draft.amount_minor, draft.currency ?? 'IDR') }}</strong>
      <span v-if="draft.category"> ({{ draft.category }})</span>, {{ draft.occurred_on }}. Save it?
    </p>
    <p v-else>{{ draft.transaction_name }}: which amount did you mean?</p>
    <div class="flex flex-wrap gap-2">
      <template v-if="draft.amount_minor == null">
        <button
          v-for="choice in draft.amount_choices ?? []"
          :key="choice"
          class="rounded border px-3 py-1"
          @click="save(choice)"
        >
          {{ formatMoney(choice, draft.currency ?? 'IDR') }}
        </button>
      </template>
      <template v-else>
        <button class="rounded bg-emerald-600 px-3 py-1 text-white" data-test="save" @click="save()">✅ Save</button>
        <button class="rounded border px-3 py-1" @click="isEditing = !isEditing">✏️ Amount</button>
      </template>
      <button class="rounded border px-3 py-1" data-test="discard" @click="discard">✖ Don't save</button>
    </div>
    <form v-if="isEditing" class="flex gap-2" @submit.prevent="saveCorrected">
      <input v-model="correctedAmount" class="rounded border px-2 py-1" placeholder="35000" aria-label="Right amount" />
      <button class="rounded bg-emerald-600 px-3 py-1 text-white">Save</button>
    </form>
    <p v-if="problem" class="text-red-700">{{ problem }}</p>
  </div>
</template>
