<script setup lang="ts">
// Asking Ava about the entries, like a chat: each answer appears as it is written.
import { ref } from 'vue'
import { Send } from 'lucide-vue-next'
import { ask, failureMessage } from '@/lib/api'
import { withoutCitations } from '@/lib/citations'
import { session } from '@/lib/session'

interface Turn {
  question: string
  answer: string
  problem: string
}

const question = ref('')
const turns = ref<Turn[]>([])
const isAnswering = ref(false)

async function streamInto(turn: Turn): Promise<void> {
  for await (const event of await ask(turn.question, session.businessId)) {
    if (event.text) turn.answer += event.text
    if (event.status === 'refused') turn.problem = `Ava refused: ${event.reason}`
    if (event.type === 'error') turn.problem = "Sorry, Ava couldn't answer that just now."
  }
}

async function send(): Promise<void> {
  turns.value.push({ question: question.value, answer: '', problem: '' })
  const turn = turns.value[turns.value.length - 1] as Turn // the reactive copy, so the answer streams in
  question.value = ''
  isAnswering.value = true
  try {
    await streamInto(turn)
  } catch (error) {
    turn.problem = failureMessage(error)
  } finally {
    isAnswering.value = false
  }
}
</script>

<template>
  <div class="mx-auto flex max-w-2xl flex-col gap-4">
    <p v-if="!turns.length" class="rounded-3xl border border-line bg-card p-5 text-muted">
      Ask about your money, for example "Berapa pengeluaran kopi bulan ini?" Ava answers from your entries and shows
      which ones it used.
    </p>
    <div v-for="(turn, index) in turns" :key="index" class="space-y-2">
      <p class="ml-auto w-fit max-w-[85%] rounded-3xl rounded-br-md bg-brand px-4 py-2 text-white">
        {{ turn.question }}
      </p>
      <p
        v-if="turn.answer"
        class="w-fit max-w-[85%] rounded-3xl rounded-bl-md border border-line bg-card px-4 py-2 whitespace-pre-line"
        data-test="answer"
      >
        {{ withoutCitations(turn.answer) }}
      </p>
      <p v-if="turn.problem" class="text-plum">{{ turn.problem }}</p>
    </div>
    <form class="flex gap-2" @submit.prevent="send">
      <input
        v-model="question"
        class="field flex-1"
        placeholder="Berapa pengeluaran kopi bulan ini?"
        aria-label="Ask Ava"
        required
      />
      <button class="btn btn-primary" :disabled="isAnswering" aria-label="Ask"><Send class="size-5" /></button>
    </form>
  </div>
</template>
