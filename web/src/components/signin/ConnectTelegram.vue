<script setup lang="ts">
// Connect Telegram (D73; boards ConnectTelegram, ConnectTelegramDone): an email sign-up links
// a chat before Yosan lets it in. The page makes a one-time t.me link; the bot asks there
// with the masked email, and on Connect the account is let in (D78). Only the bot sees the
// answer, so while the link works this page asks /api/me every few seconds until the
// account is let in, then says whose Telegram it now has. It asks from the moment the link
// is made, not from a click on Open Telegram: the QR code, Copy link, Telegram Web and the
// message by hand reach the bot without any click here, and the page stayed on Connect
// until a reload (bug 121). A refusal (Not me, or a Telegram
// with its own account) is told by the bot itself; here the link runs out and a new one can
// be made (D83). The link's minutes come from the server. While web sign-up is on (D94),
// WhatsApp is offered under it as the first chat instead (D87): its code keeps this page
// asking /api/me even after the Telegram link runs out, and done then names no Telegram.
// While the link works, it's also a QR code, Copy link and a message to send by hand, for a
// computer without the Telegram app (bug 113, ConnectElsewhere). Under it all, a way out
// (bug 111): sign out, or cancel the sign-up (ConnectLeave).
import { Clock, LoaderCircle, Send } from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { getJson } from '@/lib/api'
import { connectTelegramLink } from '@/lib/emailSignin'
import { handle } from '@/lib/person'
import type { Me } from '@/lib/types'
import StepList from '../ui/StepList.vue'
import PersonAvatar from '../ui/PersonAvatar.vue'
import ConnectElsewhere from './ConnectElsewhere.vue'
import ConnectLeave from './ConnectLeave.vue'
import ConnectWhatsAppOption from './ConnectWhatsAppOption.vue'
import GateNote from './GateNote.vue'
import WelcomeLayout from './WelcomeLayout.vue'

type Step = 'loading' | 'ready' | 'waiting' | 'expired' | 'failed' | 'done'

const CHECK_EVERY_MS = 3000 // often enough to feel immediate, light on a small server
const MS_PER_MINUTE = 60_000

// isSignUpOn: WEB_SIGNUP_ON, so WhatsApp is offered. sessionKey: the session's CSRF token,
// which changes only when this browser signs in afresh (bug 118: another tab used a /web
// link); undefined leaves that check out.
const props = defineProps<{ isSignUpOn?: boolean; sessionKey?: string }>()
const emit = defineEmits<{ connected: []; left: [] }>()
const { t } = useI18n()
const step = ref<Step>('loading')
const link = ref<{ url: string; minutes: number } | null>(null)
const who = ref<Me | null>(null)
// A WhatsApp code is out, so keep asking /api/me; Telegram's steps fold away, its button
// stays, so the code fits on the screen.
const hasStartedWhatsApp = ref(false)
const isByWhatsApp = computed(() => who.value?.has_telegram === false)
const steps = computed(() => [
  { title: t('email.connect.steps.open') },
  { title: t('email.connect.steps.start') },
  { title: t('email.connect.steps.confirm') },
])
let checker: ReturnType<typeof setInterval> | undefined
let expiry: ReturnType<typeof setTimeout> | undefined

function stopTimers(): void {
  clearInterval(checker)
  checker = undefined
  clearTimeout(expiry)
}

function startChecking(): void {
  if (checker === undefined) checker = setInterval(() => void checkConnected(), CHECK_EVERY_MS)
}

async function makeLink(): Promise<void> {
  clearTimeout(expiry)
  if (!hasStartedWhatsApp.value) stopTimers()
  step.value = 'loading'
  try {
    link.value = await connectTelegramLink()
  } catch {
    step.value = 'failed'
    return
  }
  step.value = 'ready'
  startChecking()
  expiry = setTimeout(expire, link.value.minutes * MS_PER_MINUTE)
}

function expire(): void {
  if (!hasStartedWhatsApp.value) stopTimers()
  step.value = 'expired'
}

// Opening the link only shows the wait: the page is already asking.
function startWaiting(): void {
  step.value = 'waiting'
}

function startWaitingForWhatsApp(): void {
  hasStartedWhatsApp.value = true
  startChecking()
}

// A missed check (a network blip) is simply tried again at the next tick.
async function checkConnected(): Promise<void> {
  try {
    const me = await getJson<Me>('/api/me')
    const isAnotherSession = props.sessionKey !== undefined && me.csrf_token !== props.sessionKey
    if (!me.signed_in || isAnotherSession) {
      // Signed out or cancelled in another tab (bug 116), or signed in there as someone else
      // (bug 118): this page is no longer theirs, so stop asking and let the parent reload.
      stopTimers()
      emit('left')
      return
    }
    if (me.status === 'pending') return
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
    hides-about-link
    compact
    :kicker="$t('email.connect.doneKicker')"
    :head="$t(isByWhatsApp ? 'whatsapp.firstChat.doneHead' : 'email.connect.doneHead')"
  >
    <div class="flex flex-col gap-3.5" data-test="connect-done">
      <div v-if="!isByWhatsApp" class="card flex items-center gap-3.5 rounded-[18px] p-4">
        <PersonAvatar :name="who.display_name" />
        <span class="flex min-w-0 flex-col">
          <span class="text-sm text-muted">{{ $t('email.connect.connectedAs') }}</span>
          <span class="truncate text-xl font-semibold">{{ who.display_name }}</span>
          <span v-if="who.username" class="text-sm text-muted">{{ handle(who.username) }}</span>
        </span>
      </div>
      <p class="m-0 text-[15px] leading-normal text-pretty">
        {{ $t(isByWhatsApp ? 'whatsapp.firstChat.doneBody' : 'email.connect.doneBody') }}
      </p>
      <button type="button" class="btn btn-primary" @click="emit('connected')">
        {{ $t('email.connect.continue') }}
      </button>
    </div>
  </WelcomeLayout>
  <WelcomeLayout v-else hides-about-link compact :kicker="$t('email.connect.kicker')" :head="$t('email.connect.head')">
    <div class="flex flex-col gap-3.5 short:gap-2.5" data-test="connect-telegram">
      <p class="m-0 text-[15px] leading-normal text-pretty">{{ $t('email.connect.body') }}</p>
      <!-- On a short screen the steps give way to the way out (bug 115): the Open Telegram
           button and the bot's own question carry the flow without them. -->
      <StepList v-if="!hasStartedWhatsApp" class="short:hidden" :steps="steps" data-test="connect-steps" />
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
        <ConnectElsewhere :url="link.url" />
      </template>
      <p v-else class="m-0 text-muted" role="status">{{ $t('loading.page') }}</p>
      <ConnectWhatsAppOption v-if="props.isSignUpOn" @started="startWaitingForWhatsApp" />
      <ConnectLeave @left="emit('left')" />
    </div>
  </WelcomeLayout>
</template>
