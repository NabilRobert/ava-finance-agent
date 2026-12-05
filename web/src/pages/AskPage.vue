<script setup lang="ts">
// Asking Ava about the entries; the answer appears as it is written.
import { ref } from 'vue'
import { ApiError, ask } from '@/lib/api'
import { withoutCitations } from '@/lib/citations'

const props = defineProps<{ businessId: string | null }>()
const question = ref('')
const answer = ref('')
const problem = ref('')
const isAnswering = ref(false)

async function send(): Promise<void> {
  answer.value = ''
  problem.value = ''
  isAnswering.value = true
  try {
    for await (const event of await ask(question.value, props.businessId)) {
      if (event.text) answer.value += event.text
      if (event.status === 'refused') problem.value = `Ava refused: ${event.reason}`
      if (event.type === 'error') problem.value = "Sorry, Ava couldn't answer that just now."
    }
  } catch (error) {
    problem.value = error instanceof ApiError ? `Ava refused: ${error.reason}` : "Couldn't reach Ava."
  } finally {
    isAnswering.value = false
  }
}
</script>

<template>
  <section class="space-y-3">
    <form class="flex gap-2" @submit.prevent="send">
      <input
        v-model="question"
        class="flex-1 rounded border border-stone-300 px-3 py-2"
        placeholder="Berapa pengeluaran kopi bulan ini?"
        aria-label="Ask Ava"
        required
      />
      <button class="rounded bg-stone-900 px-4 py-2 text-white disabled:opacity-50" :disabled="isAnswering">Ask</button>
    </form>
    <p v-if="answer" class="whitespace-pre-line rounded bg-white p-3" data-test="answer">
      {{ withoutCitations(answer) }}
    </p>
    <p v-if="problem" class="text-red-700">{{ problem }}</p>
  </section>
</template>
