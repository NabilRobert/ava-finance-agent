<script setup lang="ts">
// Asking Ava about the entries, like a chat: each answer appears as it is written. The
// side column starts a new conversation and lists this visit's questions; nothing of
// the conversation is kept after the page closes.
import { ArrowUp, Plus, ShieldCheck } from 'lucide-vue-next'
import { computed, nextTick, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ask } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import { session } from '@/lib/session'
import AvaMark from '@/components/ask/AvaMark.vue'
import ChatTurn, { type Turn } from '@/components/ask/ChatTurn.vue'

const { t } = useI18n()
const question = ref('')
const turns = ref<Turn[]>([])
const isAnswering = ref(false)
const bottom = ref<HTMLElement | null>(null)
const examples = computed(() => [t('ask.examples.coffee'), t('ask.examples.bills'), t('ask.examples.weekly')])
const suggestions = computed(() => [t('ask.suggestions.biggest'), t('ask.suggestions.compare')])

const clock = (): string => new Date().toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' })

async function streamInto(turn: Turn): Promise<void> {
  for await (const event of await ask(turn.question, session.businessId)) {
    if (event.text) turn.answer += event.text
    if (event.status === 'refused') turn.problem = t('common.refused', { reason: event.reason ?? '' })
    if (event.type === 'error') turn.problem = t('ask.failed')
  }
}

async function send(text = question.value): Promise<void> {
  if (!text.trim() || isAnswering.value) return
  turns.value.push({ question: text.trim(), askedAt: clock(), answer: '', problem: '' })
  const turn = turns.value[turns.value.length - 1] as Turn // the reactive copy, so the answer streams in
  question.value = ''
  isAnswering.value = true
  try {
    await streamInto(turn)
  } catch (error) {
    turn.problem = failureMessage(error)
  } finally {
    isAnswering.value = false
    await nextTick()
    bottom.value?.scrollIntoView({ block: 'end', behavior: 'smooth' })
  }
}
</script>

<template>
  <div class="grid gap-9 lg:grid-cols-[minmax(0,1fr)_250px]">
    <div class="flex max-w-[820px] flex-col gap-4">
      <div v-if="!turns.length" class="flex flex-col gap-[22px] py-4">
        <div class="flex items-center gap-[18px]">
          <AvaMark large />
          <div class="flex flex-col gap-1">
            <span class="text-[26px] leading-tight font-semibold md:text-[30px]">{{ $t('ask.emptyTitle') }}</span>
            <span class="text-base leading-normal text-muted">{{ $t('ask.emptyNote') }}</span>
          </div>
        </div>
        <div class="grid gap-2.5 sm:grid-cols-2">
          <button
            v-for="example in examples"
            :key="example"
            class="flex flex-col gap-1 rounded-xs border border-line bg-card px-4 py-3.5 text-left hover:bg-sunk"
            @click="send(example)"
          >
            <span class="text-xs tracking-[0.07em] text-brand-ink uppercase">{{ $t('ask.kindAsk') }}</span>
            <span class="text-[17px] italic">“{{ example }}”</span>
          </button>
        </div>
      </div>
      <ChatTurn
        v-for="(turn, index) in turns"
        :key="index"
        :turn="turn"
        :waiting="isAnswering && index === turns.length - 1"
      />
      <div v-if="turns.length && !isAnswering" class="flex flex-wrap gap-2">
        <button
          v-for="suggestion in suggestions"
          :key="suggestion"
          class="h-9 rounded-xs border border-line bg-page px-3.5 text-[15px] hover:bg-sunk"
          @click="send(suggestion)"
        >
          {{ suggestion }}
        </button>
      </div>
      <form
        ref="bottom"
        class="flex items-center gap-2.5 rounded-xs border border-line bg-card py-[5px] pr-[5px] pl-[18px] shadow-[0_4px_14px_rgb(6_24_32/0.06)]"
        @submit.prevent="send()"
      >
        <input
          v-model="question"
          class="min-w-0 flex-1 bg-transparent text-lg placeholder:text-muted focus:outline-none"
          :placeholder="$t('ask.placeholder')"
          :aria-label="$t('ask.placeholder')"
        />
        <button class="btn btn-primary size-11 px-0" :disabled="isAnswering" :aria-label="$t('ask.send')">
          <ArrowUp class="size-5" aria-hidden="true" />
        </button>
      </form>
      <span class="flex items-center gap-2 text-sm text-muted"
        ><ShieldCheck class="size-4 shrink-0" aria-hidden="true" />{{ $t('common.privacy') }}</span
      >
    </div>
    <aside class="flex flex-col gap-6 border-line max-lg:hidden lg:border-l lg:pl-7">
      <button class="btn btn-quiet" :disabled="!turns.length" @click="turns = []">
        <Plus class="size-4" aria-hidden="true" />{{ $t('ask.newChat') }}
      </button>
      <div v-if="turns.length" class="flex flex-col gap-0.5">
        <span class="kicker pb-1.5">{{ $t('ask.history') }}</span>
        <span v-for="(turn, index) in turns" :key="index" class="py-2 text-[15px] leading-snug">{{
          turn.question
        }}</span>
      </div>
      <div class="mt-auto flex flex-col gap-2 border-t border-line pt-4">
        <span class="kicker">{{ $t('ask.canAnswer') }}</span>
        <span class="text-[15px] leading-normal">{{ $t('ask.canAnswerNote') }}</span>
      </div>
    </aside>
  </div>
</template>
