<script setup lang="ts">
// The email half of the sign-in page (boards SignIn, SignInPassword, PasswordWrong,
// PasswordPaused, TooManyCodes; D74). An email gets a code by default; "use a password"
// swaps in the password box. Five wrong passwords pause the password, and the way on is a
// code, sent from here. Cloudflare's check sits under the form in both ways, so a code can
// go at once. The code page comes next (`code-sent`); a password signs in straight away.
import { ArrowRight, KeyRound } from 'lucide-vue-next'
import { ref } from 'vue'
import { ApiError } from '@/lib/api'
import { useBusyAction } from '@/lib/busyAction'
import { emailFailureMessage, loginWithPassword, PAUSED, type CodeSent } from '@/lib/emailSignin'
import { useCodeRequest } from '@/lib/useCodeRequest'
import BusyLabel from '../BusyLabel.vue'
import EmailField from '../EmailField.vue'
import FieldProblem from '../FieldProblem.vue'
import NoteBox from '../NoteBox.vue'
import PasswordField from '../PasswordField.vue'
import TurnstileBox from '../TurnstileBox.vue'

const props = defineProps<{ siteKey: string; startEmail?: string }>() // the last address, to fix a typo
const emit = defineEmits<{ 'code-sent': [email: string, sent: CodeSent]; 'signed-in': [] }>()
const email = ref(props.startEmail ?? '')
const password = ref('')
const isPasswordWay = ref(false)
const isPaused = ref(false)
const { isSending, problem: codeProblem, canSend, onToken, send } = useCodeRequest()
const { isBusy: isSigningIn, problem: passwordProblem, run } = useBusyAction(wordsFor)

function wordsFor(error: unknown): string {
  isPaused.value = error instanceof ApiError && error.status === PAUSED
  return isPaused.value ? '' : emailFailureMessage(error) // the paused note says it instead
}

async function sendCode(): Promise<void> {
  if (!email.value) return
  const sent = await send(email.value)
  if (sent) emit('code-sent', email.value, sent)
}

async function signInWithPassword(): Promise<void> {
  if (!email.value || !password.value || isSigningIn.value) return
  if (await run(() => loginWithPassword(email.value, password.value))) emit('signed-in')
}

function useCodeWay(): void {
  isPasswordWay.value = false
  isPaused.value = false
  password.value = ''
  passwordProblem.value = ''
}

function onSubmit(): void {
  void (isPasswordWay.value ? signInWithPassword() : sendCode())
}
</script>

<template>
  <form class="flex flex-col gap-3.5" data-test="email-start" @submit.prevent="onSubmit">
    <EmailField v-model="email" :label="$t('email.field.label')" />
    <template v-if="isPasswordWay">
      <PasswordField v-model="password" :label="$t('email.password.label')" :error="passwordProblem || undefined" />
      <template v-if="isPaused">
        <NoteBox kind="lock" warn :text="$t('email.password.paused')" data-test="password-paused" />
        <button type="button" class="btn btn-primary" :disabled="!canSend || !email" @click="sendCode">
          <BusyLabel :busy="isSending" :label="$t('email.password.sendCode')" :busy-label="$t('email.start.sending')" />
        </button>
        <FieldProblem v-if="codeProblem" :text="codeProblem" />
      </template>
      <button v-else type="submit" class="btn btn-primary" :disabled="!email || !password || isSigningIn">
        <BusyLabel :busy="isSigningIn" :label="$t('email.password.signIn')" :busy-label="$t('loading.signingIn')" />
      </button>
      <button type="button" class="w-fit text-left text-[15px] text-plum-ink" @click="useCodeWay">
        {{ $t('email.password.forgot') }}
      </button>
    </template>
    <template v-else>
      <button type="submit" class="btn btn-primary" :disabled="!canSend || !email" data-test="send-code">
        <BusyLabel :busy="isSending" :label="$t('email.start.continue')" :busy-label="$t('email.start.sending')" />
        <ArrowRight v-if="!isSending" class="size-5" aria-hidden="true" />
      </button>
      <FieldProblem v-if="codeProblem" :text="codeProblem" data-test="code-problem" />
      <button
        type="button"
        class="flex w-fit items-center gap-2 text-[15px] text-plum-ink"
        @click="isPasswordWay = true"
      >
        <KeyRound class="size-4" aria-hidden="true" />{{ $t('email.start.usePassword') }}
      </button>
    </template>
    <TurnstileBox
      ref="turnstile"
      :site-key="siteKey"
      @token="onToken"
      @failed="codeProblem = $t('email.start.checkFailed')"
    />
  </form>
</template>
