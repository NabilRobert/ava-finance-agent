<script setup lang="ts">
// The email half of the sign-in page (boards SignIn, SignInPassword, PasswordWrong,
// TooManyCodes; D74). An email gets a code by default; "use a password" swaps in the
// password box. Cloudflare's check sits under the form in both ways: a code request and a
// password each spend its token. Five wrong passwords pause the password, but the server
// answers that like any wrong one (bug 63, D85), so the words always point to a code.
// The code page comes next (`code-sent`); a password signs in straight away. "Forgot
// password?" sends the same code and opens the code page in its reset way (D92). Both ways
// check the form here first (lib/signinSchemas.ts, D93): a refused field says why and nothing
// is sent, not even Cloudflare's token. `novalidate` keeps the browser's own email check, in
// its own language, from showing before ours. On the Create way (`isSignUp`) there is no
// account yet, so no password and no "Forgot password?": only a code.
import { ArrowRight, KeyRound } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useBusyAction } from '@/lib/busyAction'
import { emailFailureMessage, loginWithPassword, type CodeSent } from '@/lib/emailSignin'
import { checkForm, codeRequestForm, passwordSignInForm, problemWords, type CheckProblem } from '@/lib/signinSchemas'
import { useCodeRequest } from '@/lib/useCodeRequest'
import BusyLabel from '../ui/BusyLabel.vue'
import EmailField from '../ui/EmailField.vue'
import FieldProblem from '../ui/FieldProblem.vue'
import PasswordField from '../ui/PasswordField.vue'
import TurnstileBox from '../ui/TurnstileBox.vue'

// startEmail: the last address, to fix a typo. isSignUp: the Create way, code only.
const props = defineProps<{ siteKey: string; startEmail?: string; isSignUp?: boolean }>()
const emit = defineEmits<{ 'code-sent': [email: string, sent: CodeSent, isReset: boolean]; 'signed-in': [] }>()
const { t } = useI18n()
const email = ref(props.startEmail ?? '')
const password = ref('')
const isPasswordChosen = ref(false)
// Computed, so a switch to the Create way with the password open falls back to the code.
const isPasswordWay = computed(() => isPasswordChosen.value && !props.isSignUp)
const emailCheck = ref<CheckProblem>() // undefined while the address passes its check
const passwordCheck = ref<CheckProblem>() // undefined while the password passes its check
const emailWords = computed(() => problemWords(t, emailCheck.value))
const { isSending, problem: codeProblem, canSend, onToken, send, token, resetCheck } = useCodeRequest()
const { isBusy: isSigningIn, problem: passwordProblem, run } = useBusyAction(emailFailureMessage)

async function sendCode(isReset = false): Promise<void> {
  const checked = checkForm(codeRequestForm, { email: email.value })
  emailCheck.value = checked.isValid ? undefined : checked.problems.email
  if (!checked.isValid) return
  const sent = await send(checked.values.email)
  if (sent) emit('code-sent', checked.values.email, sent, isReset)
}

async function signInWithPassword(): Promise<void> {
  const checkToken = token.value
  if (isSigningIn.value || checkToken === null) return
  const checked = checkForm(passwordSignInForm, { email: email.value, password: password.value })
  emailCheck.value = checked.isValid ? undefined : checked.problems.email
  passwordCheck.value = checked.isValid ? undefined : checked.problems.password
  if (!checked.isValid) return
  const { email: address, password: typed } = checked.values
  const isSignedIn = await run(() => loginWithPassword(address, typed, checkToken))
  resetCheck() // a token is good for one try
  if (isSignedIn) emit('signed-in')
}

function onCheckFailed(): void {
  const words = t('email.start.checkFailed')
  if (isPasswordWay.value) passwordProblem.value = words
  else codeProblem.value = words
}

function useCodeWay(): void {
  isPasswordChosen.value = false
  password.value = ''
  passwordProblem.value = ''
  passwordCheck.value = undefined
}

function onSubmit(): void {
  void (isPasswordWay.value ? signInWithPassword() : sendCode())
}
</script>

<template>
  <form class="flex flex-col gap-3.5" data-test="email-start" novalidate @submit.prevent="onSubmit">
    <EmailField v-model="email" :label="$t('email.field.label')" :error="emailWords || undefined" />
    <template v-if="isPasswordWay">
      <PasswordField
        v-model="password"
        :label="$t('email.password.label')"
        :error="problemWords($t, passwordCheck) || passwordProblem || undefined"
      />
      <button
        type="submit"
        class="btn btn-primary"
        :disabled="!email || !password || isSigningIn || token === null"
        data-test="password-sign-in"
      >
        <BusyLabel :busy="isSigningIn" :label="$t('email.password.signIn')" :busy-label="$t('loading.signingIn')" />
      </button>
      <FieldProblem v-if="codeProblem" :text="codeProblem" data-test="code-problem" />
      <button
        type="button"
        class="w-fit text-left text-[15px] text-plum-ink"
        :disabled="!canSend || !email"
        data-test="forgot-password"
        @click="sendCode(true)"
      >
        {{ $t('email.password.forgot') }}
      </button>
      <button type="button" class="w-fit text-left text-[15px] text-plum-ink" @click="useCodeWay">
        {{ $t('email.password.codeOnly') }}
      </button>
    </template>
    <template v-else>
      <button type="submit" class="btn btn-primary" :disabled="!canSend || !email" data-test="send-code">
        <BusyLabel :busy="isSending" :label="$t('email.start.continue')" :busy-label="$t('email.start.sending')" />
        <ArrowRight v-if="!isSending" class="size-5" aria-hidden="true" />
      </button>
      <FieldProblem v-if="codeProblem" :text="codeProblem" data-test="code-problem" />
      <button
        v-if="!isSignUp"
        type="button"
        class="flex w-fit items-center gap-2 text-[15px] text-plum-ink"
        data-test="use-password"
        @click="isPasswordChosen = true"
      >
        <KeyRound class="size-4" aria-hidden="true" />{{ $t('email.start.usePassword') }}
      </button>
    </template>
    <TurnstileBox ref="turnstile" :site-key="siteKey" @token="onToken" @failed="onCheckFailed" />
  </form>
</template>
