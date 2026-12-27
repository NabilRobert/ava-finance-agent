<script setup lang="ts">
// Sign in with Telegram (D21): Telegram's own script opens its login popup and hands
// back data it signed; the server checks that signature and its age. A link from the
// bot's /web (D77) opens LinkSignIn, where the code from the chat signs in.
// With email sign-in on (D82, `emailSiteKey` set), the email form leads (D74) and Telegram
// follows as the quiet way; until then the page shows only Telegram and the /web link
// (SignInWays draws both).
// With web sign-up on too (D94), the page opens on a choice (SignInChoice): sign in, or create
// an account. It used to open on a form that signed up any new address, so a person with an
// account made a second one by mistake. The way picked is kept for the tab (lib/signInWay.ts),
// like the code step, and the code page knows which way asked for its code (`isSignUp`).
// Sign in never creates an account, by email or by Telegram: a Telegram login Yosan doesn't
// know, from the Sign in way, opens the no-account screen (NoAccount), where Create uses the
// login the server just verified. Without a choice, Telegram signs up as it always has (D35).
// While Yosan has a WhatsApp number, the first screen also offers "Chat on WhatsApp", where
// someone new signs up in the chat itself (D89).
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { login, signUpWithProvenTelegram } from '@/lib/api'
import { keepCodeStep, keptCodeStep, type CodeStep } from '@/lib/codeStep'
import { isNoAccount } from '@/lib/emailSignin'
import { signinTokenFrom } from '@/lib/signin'
import { keepSignInWay, keptSignInWay, type SignInWay } from '@/lib/signInWay'
import type { TelegramLoginUser } from '@/lib/telegram'
import { useWhatsAppLinks } from '@/lib/whatsapp'
import EmailCode from './EmailCode.vue'
import LinkSignIn from './LinkSignIn.vue'
import NoAccount from './NoAccount.vue'
import SignInChoice from './SignInChoice.vue'
import SignInWays from './SignInWays.vue'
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
// Without sign-up there is nothing to choose: today's page, the Sign in way, with no Back.
const hasChoice = computed(() => Boolean(props.emailSiteKey) && props.isSignUpOn === true)
// A kept code step says which way asked for it, so "Change email" lands on that way's form.
const way = ref<SignInWay>(codeFor.value ? wayOf(codeFor.value) : keptSignInWay())
watch(way, keepSignInWay)
const shownWay = computed<SignInWay>(() => (hasChoice.value ? way.value : 'sign-in'))
const hasTelegramNoAccount = ref(false) // Sign in's Telegram login is on no account
const { greeting: whatsappGreeting, signIn: whatsappSignIn } = useWhatsAppLinks()

function wayOf(step: CodeStep): SignInWay {
  return step.isSignUp ? 'sign-up' : 'sign-in'
}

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
    await login(user, shownWay.value === 'sign-up' || !hasChoice.value)
    signedIn()
  } catch (error) {
    if (isNoAccount(error)) hasTelegramNoAccount.value = true
    else problem.value = t('signin.refused')
  }
}

// "Back" from the no-account screen, or its kept login ran out (`gone`): Sign in again.
function leaveTelegramNoAccount(): void {
  hasTelegramNoAccount.value = false
  way.value = 'sign-in'
}

function signedIn(): void {
  keepCodeStep(null) // a later sign-out starts at the form again
  keepSignInWay('choose') // and at the choice, not the way this sign-in took
  emit('signed-in')
}

function codeSent(email: string, sent: CodeStep['sent'], isReset: boolean): void {
  codeFor.value = { email, sent, isReset, isSignUp: shownWay.value === 'sign-up' }
}

// A new code from "Send again": kept as sent now, so its own minutes count (bug 102).
function resent(sent: CodeStep['sent']): void {
  if (codeFor.value) codeFor.value = { ...codeFor.value, sent }
}

function backToEmail(): void {
  lastEmail.value = codeFor.value?.email ?? ''
  if (codeFor.value) way.value = wayOf(codeFor.value)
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
    :is-sign-up="codeFor.isSignUp"
    :site-key="emailSiteKey"
    :is-sign-up-on="isSignUpOn"
    @signed-in="signedIn"
    @change-email="backToEmail"
    @code-sent="resent"
  />
  <WelcomeLayout v-else-if="hasTelegramNoAccount" :kicker="$t('signin.kicker')" :head="$t('email.way.noAccountHead')">
    <div class="flex flex-col gap-3.5">
      <NoAccount
        :text="$t('email.way.noAccountTelegram')"
        :other-label="$t('email.way.back')"
        :sign-up="signUpWithProvenTelegram"
        @signed-in="signedIn"
        @other="leaveTelegramNoAccount"
        @gone="leaveTelegramNoAccount"
      />
    </div>
  </WelcomeLayout>
  <SignInChoice
    v-else-if="shownWay === 'choose'"
    :whatsapp-greeting="whatsappGreeting"
    @choose="(chosen) => (way = chosen)"
  />
  <SignInWays
    v-else
    :bot-id="botId"
    :bot-username="botUsername"
    :email-site-key="emailSiteKey"
    :is-sign-up="shownWay === 'sign-up'"
    :has-choice="hasChoice"
    :is-telegram-ready="isReady"
    :start-email="lastEmail"
    :problem="problem"
    :whatsapp-greeting="whatsappGreeting"
    :whatsapp-sign-in="whatsappSignIn"
    @code-sent="codeSent"
    @signed-in="signedIn"
    @telegram="signIn"
    @switch="(chosen) => (way = chosen)"
    @back="way = 'choose'"
  />
</template>
