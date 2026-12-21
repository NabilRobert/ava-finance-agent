<script setup lang="ts">
// Connect Telegram (D73; boards ConnectTelegram, ConnectTelegramDone): an email sign-up links
// a chat before Yosan lets it in. The page makes a one-time t.me link; the bot asks there
// with the masked email, and on Connect the account is let in (D78). Only the bot sees the
// answer, so once the link is opened this page asks /api/me every few seconds until the
// account is let in, then says whose Telegram it now has. A refusal (Not me, or a Telegram
// with its own account) is told by the bot itself; here the link runs out and a new one can
// be made (D83). The link's minutes come from the server. With web sign-up on (D94), WhatsApp
// is offered below it as the first chat instead (D87, ConnectWhatsAppOption); either chat's
// answer ends the wait, so the wait outlives the Telegram link while a WhatsApp code is out.
import { Clock, LoaderCircle, Send } from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { getJson } from '@/lib/api'
import { connectTelegramLink } from '@/lib/emailSignin'
import { handle } from '@/lib/person'
import type { Me } from '@/lib/types'
import StepList from '../StepList.vue'
import PersonAvatar from '../PersonAvatar.vue'
import ConnectWhatsAppOption from './ConnectWhatsAppOption.vue'
import GateNote from './GateNote.vue'
import WelcomeLayout from './WelcomeLayout.vue'

type Step = 'loading' | 'ready' | 'waiting' | 'expired' | 'failed' | 'done'

const CHECK_EVERY_MS = 3000 // often enough to feel immediate, light on a small server
const MS_PER_MINUTE = 60_000

// Whether WhatsApp is offered as the first chat: WEB_SIGNUP_ON, from /api/me (D94)
const props = defineProps<{ isWhatsAppOffered: boolean }>()
const emit = defineEmits<{ connected: [] }>()
const { t } = useI18n()
const step = ref<Step>('loading')
const link = ref<{ url: string; minutes: number } | null>(null)
const who = ref<Me | null>(null)
const isWhatsAppOut = ref(false) // a WhatsApp code was made: keep asking past the link
const isByWhatsApp = computed(() => who.value?.has_telegram === false)
const steps = computed(() => [
  { title: t('email.connect.steps.open') },
  { title: t('email.connect.steps.start') },
  { title: t('email.connect.steps.confirm') },
])
let checker: ReturnType<typeof setInterval> | undefined
let expiry: ReturnType<typeof setTimeout> | undefined

function startChecking(): void {
  if (checker !== undefined) return // already asking
  checker = setInterval(() => void checkConnected(), CHECK_EVERY_MS)
}

function stopChecking(): void {
  clearInterval(checker)
  checker = undefined
}

function stopTimers(): void {
  stopChecking()
  clearTimeout(expiry)
}

async function makeLink(): Promise<void> {
  clearTimeout(expiry)
  if (!isWhatsAppOut.value) stopChecking() // a WhatsApp code still out keeps the wait
  step.value = 'loading'
  try {
    link.value = await connectTelegramLink()
  } catch {
    step.value = 'failed'
    return
  }
  step.value = 'ready'
  expiry = setTimeout(expire, link.value.minutes * MS_PER_MINUTE)
}

function expire(): void {
  if (!isWhatsAppOut.value) stopChecking()
  step.value = 'expired'
}

function startWaiting(): void {
  if (step.value === 'waiting') return // opened again: already checking
  step.value = 'waiting'
  startChecking()
}

function startWhatsApp(): void {
  isWhatsAppOut.value = true
  startChecking()
}

// A missed check (a network blip) is simply tried again at the next tick.
async function checkConnected(): Promise<void> {
  try {
    const me = await getJson<Me>('/api/me')
    if (!me.signed_in || me.status === 'pending') return
    who.value = me
    step.value = 'done'
    stopTimers()
  } catch {
    return
  }
}

onMounted(makeLink)
onBeforeUnmount(stopTimers)
</script>

<template>
  <WelcomeLayout
    v-if="step === 'done' && who"
    compact
    :kicker="$t('email.connect.doneKicker')"
    :head="isByWhatsApp ? $t('whatsapp.firstChat.doneHead') : $t('email.connect.doneHead')"
  >
    <div class="flex flex-col gap-3.5" data-test="connect-done">
      <div
        v-if="!isByWhatsApp"
        class="card flex items-center gap-3.5 rounded-[18px] p-4"
        data-test="connected-telegram"
      >
        <PersonAvatar :name="who.display_name" />
        <span class="flex min-w-0 flex-col">
          <span class="text-sm text-muted">{{ $t('email.connect.connectedAs') }}</span>
          <span class="truncate text-xl font-semibold">{{ who.display_name }}</span>
          <span v-if="who.username" class="text-sm text-muted">{{ handle(who.username) }}</span>
        </span>
      </div>
      <p class="m-0 text-[15px] leading-normal text-pretty">
        {{ isByWhatsApp ? $t('whatsapp.firstChat.doneBody') : $t('email.connect.doneBody') }}
      </p>
      <button type="button" class="btn btn-primary" @click="emit('connected')">
        {{ $t('email.connect.continue') }}
      </button>
    </div>
  </WelcomeLayout>
  <WelcomeLayout v-else compact :kicker="$t('email.connect.kicker')" :head="$t('email.connect.head')">
    <div class="flex flex-col gap-3.5" data-test="connect-telegram">
      <p class="m-0 text-[15px] leading-normal text-pretty">{{ $t('email.connect.body') }}</p>
      <StepList :steps="steps" />
      <template v-if="step === 'expired' || step === 'failed'">
        <GateNote kind="gone" :text="$t(step === 'expired' ? 'email.connect.expired' : 'email.connect.failed')" />
        <button type="button" class="btn btn-primary" data-test="new-link" @click="makeLink">
          {{ $t('email.connect.newLink') }}
        </button>
      </template>
      <template v-else-if="link && step !== 'loading'">
        <a
          :href="link.url"
          class="btn no-underline"
          :class="step === 'waiting' ? 'btn-quiet' : 'btn-primary'"
          target="_blank"
          rel="noopener"
          data-test="open-telegram"
          @click="startWaiting"
        >
          <Send class="size-5" aria-hidden="true" />{{ $t('email.connect.open') }}
        </a>
        <span
          v-if="step === 'waiting'"
          class="flex items-center gap-2 text-[15px]"
          role="status"
          data-test="connect-waiting"
        >
          <LoaderCircle class="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />{{
            $t('email.connect.waiting')
          }}
        </span>
        <span class="flex items-start gap-2 text-[13px] leading-[1.45] text-muted">
          <Clock class="mt-px size-[15px] shrink-0" aria-hidden="true" />{{
            $t('email.connect.note', { minutes: link.minutes })
          }}
        </span>
      </template>
      <p v-else class="m-0 text-muted" role="status">{{ $t('loading.page') }}</p>
      <ConnectWhatsAppOption v-if="props.isWhatsAppOffered" @started="startWhatsApp" />
    </div>
  </WelcomeLayout>
</template>
