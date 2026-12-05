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
// Changing it here is remembered by Ava for this person's next entries (D31).
const category = ref(props.draft.category ?? '')
const correctedAmount = ref('')
const problem = ref('')

async function save(amountMinor?: number): Promise<void> {
  problem.value = ''
  try {
    const changedCategory = category.value && category.value !== props.draft.category ? category.value : undefined
    const body = { amount_minor: amountMinor, category: changedCategory, business_id: props.businessId }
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
  <div class="space-y-3 rounded-2xl border border-plum/40 bg-page p-4" data-test="draft">
    <p v-if="draft.amount_minor != null">
      {{ draft.direction === 'income' ? 'Income' : 'Spent' }}: {{ draft.transaction_name }},
      <strong>{{ formatMoney(draft.amount_minor, draft.currency ?? 'IDR') }}</strong
      >, {{ draft.occurred_on }}. Save it?
    </p>
    <label v-if="draft.category_choices?.length" class="flex items-center gap-2 text-sm">
      <span class="text-muted">Category</span>
      <select v-model="category" class="field py-1" aria-label="Category" data-test="category">
        <option v-for="choice in draft.category_choices" :key="choice" :value="choice">{{ choice }}</option>
      </select>
    </label>
    <p v-else>{{ draft.transaction_name }}: which amount did you mean?</p>
    <div class="flex flex-wrap gap-2">
      <template v-if="draft.amount_minor == null">
        <button v-for="choice in draft.amount_choices ?? []" :key="choice" class="btn btn-quiet" @click="save(choice)">
          {{ formatMoney(choice, draft.currency ?? 'IDR') }}
        </button>
      </template>
      <template v-else>
        <button class="btn btn-primary" data-test="save" @click="save()">✅ Save</button>
        <button class="btn btn-quiet" @click="isEditing = !isEditing">✏️ Amount</button>
      </template>
      <button class="btn btn-quiet" data-test="discard" @click="discard">✖ Don't save</button>
    </div>
    <form v-if="isEditing" class="flex gap-2" @submit.prevent="saveCorrected">
      <input v-model="correctedAmount" class="field" placeholder="35000" aria-label="Right amount" />
      <button class="btn btn-primary">Save</button>
    </form>
    <p v-if="problem" class="text-plum">{{ problem }}</p>
  </div>
</template>
