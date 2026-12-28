<script setup lang="ts">
// Ask: questions and entries in one conversation, "sama saja": the person's thread in this
// scope, the same one Telegram shows (D37). On a desktop the chat is a fixed column, newest
// at the bottom under a fading top edge, the composer pinned below, and a side column for
// "Topik baru" and Riwayat, the thread's messages by day. On a phone the composer sits just
// above the bottom bar, and the bell (D142) sits in its header.
import { KeyRound, Lock, Plus, ShieldCheck } from 'lucide-vue-next'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useChat } from '@/lib/chat'
import { dayLabel, historyByDay } from '@/lib/chatThread'
import { session } from '@/lib/session'
import AskComposer from '@/components/ask/AskComposer.vue'
import AskEmpty from '@/components/ask/AskEmpty.vue'
import AvaMark from '@/components/ask/AvaMark.vue'
import ChatTurn from '@/components/ask/ChatTurn.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import PageBell from '@/components/bell/PageBell.vue'
import { bell } from '@/lib/bell'

const { t } = useI18n()
const { turns, isBusy, isLoading, problem, load, send, retry, saved, discarded, rate, startTopic, follow } = useChat(
  () => session.businessId,
)
const log = ref<HTMLElement | null>(null)
const composer = ref<InstanceType<typeof AskComposer> | null>(null)
// The chips after an answer: the quick questions code answers with no model (D125; the
// bots' are in ask/quick_questions.py, with the same questions), then a comparison for
// the agent. Each chip shows a short label and asks its whole question.
const suggestions = computed(() => [
  { label: t('ask.suggestions.thisMonth'), question: t('ask.quickQuestions.thisMonth') },
  { label: t('ask.suggestions.left'), question: t('ask.quickQuestions.left') },
  { label: t('ask.suggestions.byCategory'), question: t('ask.quickQuestions.byCategory') },
  { label: t('ask.suggestions.compare'), question: t('ask.suggestions.compare') },
])
const history = computed(() => historyByDay(turns.value))
let stopFollowing = (): void => undefined

// Started before the first render, so the page opens on the thread placeholder rather
// than flashing the welcome first.
void load()
onMounted(() => (stopFollowing = follow()))
onBeforeUnmount(() => stopFollowing())
watch(() => session.businessId, load) // each business has its own thread

function showTurn(id: number): void {
  document.getElementById(`turn-${id}`)?.scrollIntoView?.({ behavior: 'smooth', block: 'center' })
}

// Keep the newest message in view as answers stream in. A thread that has just arrived
// jumps straight to its end: scrolling smoothly through all of it looked like the page
// loading a second time. On a desktop the thread scrolls in its own box; on a phone it
// scrolls with the page, under the composer and the bottom bar.
let hasJustArrived = true
watch(
  () => [isLoading.value, ...turns.value.map((turn) => turn.answer.length + Number(turn.isDone))].join(),
  async () => {
    if (isLoading.value) {
      hasJustArrived = true
      return
    }
    await nextTick()
    const behavior = hasJustArrived ? 'auto' : 'smooth'
    const box = log.value
    if (box && box.scrollHeight > box.clientHeight) box.scrollTo?.({ top: box.scrollHeight, behavior })
    else window.scrollTo?.({ top: document.documentElement.scrollHeight, behavior })
    hasJustArrived = false
  },
)
</script>

<template>
  <!-- data-still: the phone's text box is fixed inside, so the page fades in without moving. -->
  <div class="grid grid-cols-1 gap-9 lg:grid-cols-[minmax(0,1fr)_250px]" data-still>
    <div class="flex min-w-0 flex-col gap-3 md:h-[calc(100dvh-170px)]">
      <header v-if="turns.length" class="flex items-center gap-3 md:hidden">
        <AvaMark size="header" />
        <span class="flex min-w-0 flex-1 flex-col">
          <h1 class="m-0 text-[22px] leading-tight">{{ $t('ask.title') }}</h1>
          <span class="flex items-center gap-1.5 text-[13px] text-muted"
            ><Lock class="size-3" aria-hidden="true" />{{ $t('ask.onlyFromYours') }}</span
          >
        </span>
        <button
          type="button"
          class="flex h-[38px] shrink-0 items-center gap-1.5 rounded-[14px] border border-line bg-card px-3 text-[13px] font-bold"
          :disabled="isBusy"
          data-test="new-topic"
          @click="startTopic"
        >
          <Plus class="size-4" aria-hidden="true" />{{ $t('ask.newChat') }}
        </button>
        <PageBell />
      </header>
      <!-- Before the first question the phone has no header: the bell gets a row of its own. -->
      <div v-else-if="bell.isOn" class="flex justify-end md:hidden"><PageBell /></div>
      <div v-if="isLoading" class="flex-1">
        <LoadingBlock kind="chat" />
        <p class="sr-only" role="status">{{ $t('loading.thread') }}</p>
      </div>
      <AskEmpty v-else-if="!turns.length" class="max-md:pb-32" @pick="send($event, [])" />
      <div
        v-else
        ref="log"
        class="flex flex-1 flex-col gap-3 pt-1 max-md:pb-44 md:min-h-0 md:overflow-y-auto md:[mask-image:linear-gradient(to_bottom,transparent_0,#000_56px)]"
      >
        <div class="mt-auto" />
        <ChatTurn
          v-for="(turn, index) in turns"
          :id="`turn-${turn.id}`"
          :key="turn.id"
          :turn="turn"
          :business-id="session.businessId"
          :waiting="isBusy && index === turns.length - 1"
          @saved="saved(turn, $event)"
          @discarded="discarded(turn)"
          @rate="rate(turn, $event)"
          @retry="retry(turn)"
        />
      </div>
      <div
        class="flex flex-col gap-2 max-md:fixed max-md:inset-x-0 max-md:bottom-[72px] max-md:z-10 max-md:bg-linear-to-b max-md:from-transparent max-md:to-page max-md:to-30% max-md:px-3 max-md:pt-6 max-md:pb-2.5"
      >
        <div v-if="turns.length && !isBusy" class="flex gap-2 overflow-x-auto max-md:flex-nowrap md:flex-wrap">
          <button
            v-for="suggestion in suggestions"
            :key="suggestion.label"
            class="h-9 shrink-0 rounded-xl border border-line bg-card px-3.5 text-[15px] transition duration-(--dur-ui) hover:-translate-y-px hover:border-plum hover:text-plum-ink md:bg-page"
            @click="send(suggestion.question, [])"
          >
            {{ suggestion.label }}
          </button>
          <button
            class="h-9 shrink-0 rounded-xl border border-line bg-card px-3.5 text-[15px] transition duration-(--dur-ui) hover:-translate-y-px hover:border-plum hover:text-plum-ink md:bg-page"
            @click="composer?.focus()"
          >
            {{ $t('ask.suggestions.note') }}
          </button>
        </div>
        <ProblemNote v-if="problem" :text="problem" />
        <AskComposer ref="composer" :busy="isBusy" @send="send" />
        <span class="flex items-center gap-2 text-sm text-muted max-md:hidden">
          <ShieldCheck class="size-4 shrink-0" aria-hidden="true" />{{
            turns.length ? $t('common.privacy') : $t('ask.privacyShort')
          }}
        </span>
        <!-- D35: on phones too, where people paste a code from another app straight in. -->
        <span class="flex items-center gap-2 text-[13px] text-muted md:text-sm" data-test="no-secrets">
          <KeyRound class="size-4 shrink-0" aria-hidden="true" />{{ $t('ask.noSecrets') }}
          <RouterLink to="/terms" class="text-plum-ink hover:underline">{{ $t('agreement.termsLink') }}</RouterLink>
        </span>
      </div>
    </div>
    <!-- As tall as the chat column, so a long Riwayat scrolls inside it rather than
         stretching the page (and the side menu with it). -->
    <aside class="flex flex-col gap-6 border-line max-lg:hidden lg:h-[calc(100dvh-170px)] lg:border-l lg:pl-7">
      <button class="btn btn-quiet" :disabled="isBusy || !turns.length" @click="startTopic">
        <Plus class="size-4" aria-hidden="true" />{{ $t('ask.newChat') }}
      </button>
      <div class="flex min-h-0 flex-col gap-0.5 overflow-y-auto">
        <span class="kicker pb-1.5">{{ $t('ask.history') }}</span>
        <span v-if="!history.length" class="text-[15px] leading-snug text-muted">{{ $t('ask.historyEmpty') }}</span>
        <template v-for="group in history" :key="group.day">
          <span class="pt-2 pb-1 text-[13px] font-semibold text-muted">{{ dayLabel(group.day) }}</span>
          <button
            v-for="turn in group.turns"
            :key="turn.id"
            class="-mx-2.5 flex flex-col gap-px rounded-xl px-2.5 py-2 text-left hover:bg-sunk"
            :class="turn === turns[turns.length - 1] ? 'bg-sunk' : ''"
            @click="showTurn(turn.id)"
          >
            <span class="text-[15px] leading-snug">{{ turn.text }}</span>
            <span class="text-[13px] text-muted">{{ turn.askedAt }}</span>
          </button>
        </template>
      </div>
      <div class="mt-auto flex flex-col gap-2 border-t border-line pt-4">
        <span class="kicker">{{ $t('ask.canAnswer') }}</span>
        <span class="text-[15px] leading-normal">{{ $t('ask.canAnswerNote') }}</span>
      </div>
    </aside>
  </div>
</template>
