<script setup lang="ts">
// The emailed code's page (boards CodeSent, CodeWrong, CodeExpired; D74). The code's digits
// and minutes come from the server's answer to the send. Its text says "if this email is on
// an account", since the answer is the same either way (D92). A wrong code says how many tries
// are left; a used, expired or out-of-tries code offers a new one or another address. A
// new code can be asked for after a short wait, behind Cloudflare's check like the first.
// In its reset way (`isReset`, from "Forgot password?"; D92) the code comes with a new
// password, which saves it and signs in. The code, and a reset's password, are checked here
// first (lib/signinSchemas.ts, D93); the server's minimum length still refuses a short one.
import { ArrowRight, Clock, Mail } from 'lucide-vue-next'
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/lib/api'
import { BAD_ADDRESS, GONE, loginWithEmailCode, numberIn, resetPassword, WRONG, type CodeSent } from '@/lib/emailSignin'
import { checkForm, codeForm, newPasswordForm, problemWords, type CheckProblem } from '@/lib/signinSchemas'
import type { Lang } from '@/lib/preferences'
import { useCodeRequest } from '@/lib/useCodeRequest'
import BusyLabel from '../ui/BusyLabel.vue'
import CodeInput from '../ui/CodeInput.vue'
import FieldProblem from '../ui/FieldProblem.vue'
import NoteBox from '../ui/NoteBox.vue'
import PasswordField from '../ui/PasswordField.vue'
import TurnstileBox from '../ui/TurnstileBox.vue'
import GateNote from './GateNote.vue'
import WelcomeLayout from './WelcomeLayout.vue'

// A short pause before a second code, so a slow email isn't chased by another. The server's
// own limit (3 codes in 15 minutes) still holds behind it.
const RESEND_WAIT_SECONDS = 60
const SECONDS_PER_MINUTE = 60

const props = defineProps<{
  email: string
  sent: CodeSent
  siteKey: string
  isReset?: boolean
  isSignUpOn?: boolean // every address was sent a code, so the page can say so (D94)
}>()
// code-sent: "Send again" sent a new code, so SignIn keeps the step from now (bug 102).
const emit = defineEmits<{ 'signed-in': []; 'change-email': []; 'code-sent': [sent: CodeSent] }>()
const { locale, t } = useI18n()
const current = ref<CodeSent>(props.sent) // a new code may come with new numbers
const code = ref('')
const triesLeft = ref<number | null>(null) // set only after a wrong code, for its warning
const isExpired = ref(false)
const isSigningIn = ref(false)
const isResent = ref(false)
const resendIn = ref(RESEND_WAIT_SECONDS)
const codeBoxes = ref<InstanceType<typeof CodeInput> | null>(null)
const { isSending, problem: resendProblem, canSend, onToken, send } = useCodeRequest()
const newPassword = ref('')
const isPasswordShort = ref(false) // the server refused it (422) for its minimum length
const codeCheck = ref<CheckProblem>() // undefined while the code passes its check
const passwordCheck = ref<CheckProblem>() // undefined while a reset's password passes its check
const codeWords = computed(() => problemWords(t, codeCheck.value, { digits: current.value.code_digits }))
const passwordWords = computed(
  () => problemWords(t, passwordCheck.value) || (isPasswordShort.value ? t('email.reset.tooShort') : ''),
)
const isComplete = computed(
  () => code.value.length === current.value.code_digits && (!props.isReset || newPassword.value !== ''),
)
const waitLabel = computed(() => {
  const seconds = String(resendIn.value % SECONDS_PER_MINUTE).padStart(2, '0')
  return `${Math.floor(resendIn.value / SECONDS_PER_MINUTE)}:${seconds}`
})
let ticker: ReturnType<typeof setInterval> | undefined

function startWait(): void {
  clearInterval(ticker)
  resendIn.value = RESEND_WAIT_SECONDS
  ticker = setInterval(() => {
    resendIn.value = Math.max(resendIn.value - 1, 0)
    if (resendIn.value === 0) clearInterval(ticker)
  }, 1000)
}

onMounted(startWait)
onBeforeUnmount(() => clearInterval(ticker))

function noteRefusal(error: unknown): void {
  isPasswordShort.value = error instanceof ApiError && error.status === BAD_ADDRESS
  const isWrong = error instanceof ApiError && error.status === WRONG
  triesLeft.value = isWrong ? numberIn(error, 'tries_left') : null
  isExpired.value = (error instanceof ApiError && error.status === GONE) || triesLeft.value === 0
}

// The code to send, cleaned; null when it or a reset's new password is refused (each says why).
function checkCode(): string | null {
  const codeChecked = checkForm(codeForm(current.value.code_digits), { code: code.value })
  codeCheck.value = codeChecked.isValid ? undefined : codeChecked.problems.code
  const passwordChecked = checkForm(newPasswordForm(), { password: newPassword.value })
  passwordCheck.value = props.isReset && !passwordChecked.isValid ? passwordChecked.problems.password : undefined
  if (!codeChecked.isValid || passwordCheck.value !== undefined) return null
  return codeChecked.values.code
}

// On success the button keeps saying "Signing in…" until the app swaps this page out.
async function signIn(): Promise<void> {
  if (!isComplete.value || isSigningIn.value) return
  const typedCode = checkCode()
  if (typedCode === null) return
  isSigningIn.value = true
  try {
    const language = locale.value as Lang
    if (props.isReset) await resetPassword(props.email, typedCode, newPassword.value, language)
    else await loginWithEmailCode(props.email, typedCode, language)
    emit('signed-in')
  } catch (error) {
    isSigningIn.value = false
    noteRefusal(error)
    if (isPasswordShort.value) return // the code is still good: only the password changes
    code.value = ''
    await nextTick() // the boxes come back on before they can take focus
    codeBoxes.value?.focus()
  }
}

async function sendAgain(): Promise<void> {
  const sent = await send(props.email)
  if (!sent) return
  current.value = sent
  emit('code-sent', sent)
  isExpired.value = false
  triesLeft.value = null
  isResent.value = true
  startWait()
}
</script>

<template>
  <WelcomeLayout
    hides-about-link
    compact
    :kicker="$t('email.code.kicker')"
    :head="$t(isReset ? 'email.reset.head' : 'email.code.head')"
  >
    <div class="flex flex-col gap-3.5 short:gap-2.5">
      <template v-if="isExpired">
        <GateNote kind="gone" :text="$t('email.code.expired')" data-test="code-expired" />
        <button type="button" class="btn btn-primary" :disabled="!canSend" @click="sendAgain">
          <BusyLabel :busy="isSending" :label="$t('email.code.newCode')" :busy-label="$t('email.start.sending')" />
        </button>
      </template>
      <form v-else class="flex flex-col gap-3.5 short:gap-2.5" data-test="code-form" @submit.prevent="signIn">
        <i18n-t
          :keypath="isSignUpOn && !isReset ? 'email.code.sent' : 'email.code.sentIfKnown'"
          tag="p"
          class="m-0 text-[15px] leading-normal text-pretty"
          scope="global"
        >
          <template #email
            ><b>{{ email }}</b></template
          >
          <template #digits>{{ current.code_digits }}</template>
          <template #minutes>{{ current.minutes }}</template>
        </i18n-t>
        <div class="flex flex-col gap-2.5">
          <CodeInput
            ref="codeBoxes"
            v-model="code"
            :length="current.code_digits"
            :label="$t('email.code.group', { length: current.code_digits })"
            :error="triesLeft !== null && code === ''"
            :disabled="isSigningIn"
            @complete="signIn"
          />
          <FieldProblem v-if="triesLeft !== null" :text="$t('email.code.wrong', { tries: triesLeft })" />
          <FieldProblem v-else-if="codeWords" :text="codeWords" />
        </div>
        <PasswordField
          v-if="isReset"
          v-model="newPassword"
          is-new
          :label="$t('email.password.newLabel')"
          :hint="$t('email.reset.note')"
          :error="passwordWords || undefined"
          :disabled="isSigningIn"
          data-test="reset-password"
        />
        <button type="submit" class="btn btn-primary" :disabled="!isComplete || isSigningIn">
          <BusyLabel
            :busy="isSigningIn"
            :label="$t(isReset ? 'email.reset.save' : 'email.code.continue')"
            :busy-label="$t('loading.signingIn')"
          />
          <ArrowRight v-if="!isSigningIn" class="size-5" aria-hidden="true" />
        </button>
        <span v-if="resendIn > 0" class="flex items-center gap-2 text-[13px] text-muted" data-test="resend-wait">
          <Clock class="size-[15px] shrink-0" aria-hidden="true" />{{ $t('email.code.resendIn', { time: waitLabel }) }}
        </span>
        <button
          v-else
          type="button"
          class="w-fit text-left text-[15px] text-plum-ink"
          :disabled="!canSend"
          data-test="resend"
          @click="sendAgain"
        >
          {{ $t('email.code.resend') }}
        </button>
        <span v-if="isResent" class="text-[13px] text-muted" role="status">{{ $t('email.code.resent') }}</span>
        <NoteBox kind="info" :text="$t('email.code.spam')" />
      </form>
      <FieldProblem v-if="resendProblem" :text="resendProblem" />
      <button type="button" class="flex w-fit items-center gap-2 text-[15px] text-muted" @click="emit('change-email')">
        <Mail class="size-4" aria-hidden="true" />{{ $t('email.code.changeEmail') }}
      </button>
      <TurnstileBox ref="turnstile" :site-key="siteKey" @token="onToken" />
    </div>
  </WelcomeLayout>
</template>
