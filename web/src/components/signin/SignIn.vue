<script setup lang="ts">
// Sign in with Telegram (D21): Telegram's own script opens its login popup and hands
// back data it signed; the server checks that signature and its age. A link from the
// bot's /web (D77) opens LinkSignIn, where the code from the chat signs in.
// With email sign-in on (D82, `emailSiteKey` set), the email form leads (D74) and Telegram
// follows as the quiet way; until then the page shows only Telegram and the /web link.
// With web sign-up on too (D94), an address on no account is sent a code like any other.
// With email on, the bot's /web steps fold behind "Already use the bot?", so the page fits
// the screen with no scroll; with Telegram the only way in, they stay open.
import { ChevronDown, Send } from 'lucide-vue-next'
import { computed, onMounted, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { login } from '@/lib/api'
import { keepCodeStep, keptCodeStep, type CodeStep } from '@/lib/codeStep'
import { signinTokenFrom } from '@/lib/signin'
import type { TelegramLoginUser } from '@/lib/telegram'
import StepList from '../ui/StepList.vue'
import EmailCode from './EmailCode.vue'
import EmailStart from './EmailStart.vue'
import GateNote from './GateNote.vue'
import LinkSignIn from './LinkSignIn.vue'
import WelcomeLayout from './WelcomeLayout.vue'

const TELEGRAM_SCRIPT = 'https://telegram.org/js/telegram-widget.js?22'

const props = defineProps<{
  botId: string | null
  botUsername: string | null
  emailSiteKey?: string | null // Turnstile's key, only while email sign-in is on (D82)
  isSignUpOn?: boolean // an email on no account may open one (D94)
}>()
const emit = defineEmits<{ 'signed-in': [] }>()
const { t } = useI18n()
const problem = ref('')
const isReady = ref(Boolean(window.Telegram))
const route = useRoute()
const router = useRouter()
const linkToken = ref<string | null>(null) // from the bot's /web link, until signed in or left
// An emailed code's page; `isReset` when it was asked for by "Forgot password?" (D92). Kept
// for the tab (lib/codeStep.ts), so a look at the agreement and back still finds it.
const codeFor = ref<CodeStep | null>(keptCodeStep())
watch(codeFor, keepCodeStep)
const lastEmail = ref('') // back from the code page, the form keeps the address
const isBotHelpOpen = ref(false) // "Already use the bot?" unfolded, with email on
const isBotHelpShown = computed(() => !props.emailSiteKey || isBotHelpOpen.value)
// Shown and hidden, never removed, so the toggle's aria-controls always names it.
const botHelpId = useId()
const bot = computed(() => (props.botUsername ? `@${props.botUsername}` : 'bot Yosan'))
const botSteps = computed(() => [
  { title: t('signin.steps.open', { bot: bot.value }) },
  { title: t('signin.steps.web') },
  { title: t('signin.steps.tap') },
])

// Read through the router once its first navigation is done; clearing the address
// before that would be undone when it finishes.
async function takeLinkFromAddress(): Promise<void> {
  await router.isReady()
  linkToken.value = signinTokenFrom(route.hash)
  if (!linkToken.value) return
  await router.replace({ hash: '' }) // off the address bar and the history
}

function loadTelegramScript(): void {
  if (window.Telegram) return
  const script = document.createElement('script')
  script.src = TELEGRAM_SCRIPT
  script.async = true
  script.onload = () => (isReady.value = true)
  script.onerror = () => (problem.value = t('signin.widgetFailed'))
  document.head.appendChild(script)
}

onMounted(() => {
  void takeLinkFromAddress()
  loadTelegramScript()
})
// A link opened while this page is already showing changes only the address's # part.
watch(
  () => route.hash,
  (hash) => {
    if (signinTokenFrom(hash)) void takeLinkFromAddress()
  },
)

async function signedBy(user: TelegramLoginUser | false): Promise<void> {
  if (!user) return // the person closed the popup
  try {
    await login(user)
    signedIn()
  } catch {
    problem.value = t('signin.refused')
  }
}

function signedIn(): void {
  keepCodeStep(null) // a later sign-out starts at the form again
  emit('signed-in')
}

// A new code from "Send again": kept as sent now, so its own minutes count (bug 102).
function resent(sent: CodeStep['sent']): void {
  if (codeFor.value) codeFor.value = { ...codeFor.value, sent }
}

function backToEmail(): void {
  lastEmail.value = codeFor.value?.email ?? ''
  codeFor.value = null
}

function signIn(): void {
  if (!props.botId || !window.Telegram) return
  window.Telegram.Login.auth({ bot_id: props.botId, request_access: 'write' }, signedBy)
}
</script>

<template>
  <LinkSignIn
    v-if="linkToken"
    :key="linkToken"
    :token="linkToken"
    :bot-username="botUsername"
    @signed-in="signedIn"
    @leave="linkToken = null"
  />
  <EmailCode
    v-else-if="codeFor && emailSiteKey"
    :email="codeFor.email"
    :sent="codeFor.sent"
    :is-reset="codeFor.isReset"
    :site-key="emailSiteKey"
    :is-sign-up-on="isSignUpOn"
    @signed-in="signedIn"
    @change-email="backToEmail"
    @code-sent="resent"
  />
  <WelcomeLayout v-else :kicker="$t('signin.kicker')" :head="$t('signin.head')">
    <div class="flex flex-col gap-[22px] short:gap-3.5">
      <template v-if="emailSiteKey">
        <EmailStart
          :site-key="emailSiteKey"
          :start-email="lastEmail"
          @code-sent="(email, sent, isReset) => (codeFor = { email, sent, isReset })"
          @signed-in="signedIn"
        />
        <div class="flex items-center gap-3 text-sm text-muted">
          <span class="h-px flex-1 bg-line" />{{ $t('email.start.or') }}<span class="h-px flex-1 bg-line" />
        </div>
      </template>
      <button
        class="btn"
        :class="emailSiteKey ? 'btn-quiet' : 'btn-primary'"
        :disabled="!isReady || !botId"
        data-test="telegram-sign-in"
        @click="signIn"
      >
        <Send class="size-5" aria-hidden="true" />{{ $t(emailSiteKey ? 'email.start.telegram' : 'signin.telegram') }}
      </button>
      <p v-if="!botId" class="m-0 text-sm text-muted">{{ $t('signin.notSetUp') }}</p>
      <button
        v-if="emailSiteKey"
        type="button"
        class="flex w-fit items-center gap-1.5 text-[15px] font-bold"
        :aria-expanded="isBotHelpOpen"
        :aria-controls="botHelpId"
        data-test="bot-help"
        @click="isBotHelpOpen = !isBotHelpOpen"
      >
        {{ $t('email.start.alreadyBot') }}
        <ChevronDown
          class="size-4 transition-transform motion-reduce:transition-none"
          :class="{ 'rotate-180': isBotHelpOpen }"
          aria-hidden="true"
        />
      </button>
      <div v-else class="flex items-center gap-3 text-sm text-muted">
        <span class="h-px flex-1 bg-line" />{{ $t('signin.orBot') }}<span class="h-px flex-1 bg-line" />
      </div>
      <div v-show="isBotHelpShown" :id="botHelpId" class="flex flex-col gap-[22px] short:gap-3.5" data-test="bot-steps">
        <StepList :steps="botSteps" quiet />
        <a
          v-if="botUsername"
          :href="`https://t.me/${botUsername}`"
          class="btn btn-quiet no-underline"
          target="_blank"
          rel="noopener"
        >
          {{ $t('signin.openBot', { bot }) }}
        </a>
        <span class="text-sm leading-normal text-pretty text-muted">{{ $t('signin.newHere') }}</span>
      </div>
      <GateNote v-if="problem" kind="link" :text="problem" />
    </div>
  </WelcomeLayout>
</template>
