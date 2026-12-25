<script setup lang="ts">
// Adding or changing the account's email (board AddEmail; D74, D92). First the address, with
// the email clause and Cloudflare's check; sending the code accepts the clause shown
// (`noticeVersion`), and the emailed code saves the address and records it. An address
// another account has is refused when the code is typed (the server checks it then), and
// a gone code goes back to the address with its reason. The address and the code are
// checked here first (lib/signinSchemas.ts, D93): a refused one says why and sends nothing.
// `novalidate` keeps the browser's own email check, in its own language, from showing first.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/lib/api'
import { askAddEmailCode, emailFailureMessage, numberIn, saveEmail, WRONG, type CodeSent } from '@/lib/emailSignin'
import { checkForm, codeForm, codeRequestForm, problemWords, type CheckProblem } from '@/lib/signinSchemas'
import type { Lang } from '@/lib/preferences'
import { useCodeRequest } from '@/lib/useCodeRequest'
import BusyLabel from '../ui/BusyLabel.vue'
import CodeInput from '../ui/CodeInput.vue'
import EmailField from '../ui/EmailField.vue'
import FieldProblem from '../ui/FieldProblem.vue'
import NoteBox from '../ui/NoteBox.vue'
import TurnstileBox from '../ui/TurnstileBox.vue'

const props = defineProps<{ siteKey: string; noticeVersion: number }>()
const emit = defineEmits<{ saved: [email: string]; cancel: [] }>()
const { locale, t } = useI18n()
const email = ref('')
const sent = ref<CodeSent | null>(null)
const code = ref('')
const isSaving = ref(false)
const saveProblem = ref('')
const emailCheck = ref<CheckProblem>() // undefined while the address passes its check
const {
  isSending,
  problem: sendProblem,
  canSend,
  onToken,
  send,
} = useCodeRequest((address, language, token) => askAddEmailCode(address, language, token, props.noticeVersion))
const isWrongCode = computed(() => saveProblem.value !== '' && code.value === '')

async function sendCode(): Promise<void> {
  const checked = checkForm(codeRequestForm, { email: email.value })
  emailCheck.value = checked.isValid ? undefined : checked.problems.email
  if (!checked.isValid) return
  email.value = checked.values.email
  saveProblem.value = ''
  sent.value = await send(checked.values.email)
}

// Only a wrong code with tries left stays on the code; a gone code or a taken address doesn't.
function canTryAgain(error: unknown): boolean {
  return error instanceof ApiError && error.status === WRONG && (numberIn(error, 'tries_left') ?? 0) > 0
}

async function saveWithCode(): Promise<void> {
  if (!sent.value || code.value.length !== sent.value.code_digits || isSaving.value) return
  const checked = checkForm(codeForm(sent.value.code_digits), { code: code.value })
  saveProblem.value = checked.isValid ? '' : problemWords(t, checked.problems.code, { digits: sent.value.code_digits })
  if (!checked.isValid) return
  isSaving.value = true
  try {
    await saveEmail(email.value, checked.values.code, locale.value as Lang, props.noticeVersion)
    emit('saved', email.value)
  } catch (error) {
    saveProblem.value = emailFailureMessage(error)
    if (!canTryAgain(error)) sent.value = null // back to the address, with the reason
    code.value = ''
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <div class="flex flex-col gap-3 pt-1" data-test="email-change">
    <form v-if="sent" class="flex flex-col gap-3" data-test="email-code" @submit.prevent="saveWithCode">
      <i18n-t
        keypath="email.code.sent"
        tag="p"
        class="m-0 text-[14px] leading-normal text-pretty wraps-anywhere"
        scope="global"
      >
        <template #email
          ><b>{{ email }}</b></template
        >
        <template #digits>{{ sent.code_digits }}</template>
        <template #minutes>{{ sent.minutes }}</template>
      </i18n-t>
      <CodeInput
        v-model="code"
        :length="sent.code_digits"
        :label="$t('email.code.group', { length: sent.code_digits })"
        :error="isWrongCode"
        :disabled="isSaving"
        @complete="saveWithCode"
      />
      <FieldProblem v-if="saveProblem" :text="saveProblem" />
      <NoteBox kind="info" :text="$t('email.code.spam')" />
    </form>
    <form v-else class="flex flex-col gap-3" novalidate @submit.prevent="sendCode">
      <EmailField
        v-model="email"
        :label="$t('email.account.newEmail')"
        :error="problemWords($t, emailCheck) || undefined"
        :disabled="isSending"
      />
      <NoteBox kind="lock" :text="$t('email.account.stored')" />
      <i18n-t
        keypath="email.account.clause"
        tag="p"
        class="m-0 text-[13px] leading-normal text-muted"
        scope="global"
        data-test="email-clause"
      >
        <template #terms
          ><RouterLink to="/terms" class="font-semibold">{{ $t('email.account.termsLink') }}</RouterLink></template
        >
      </i18n-t>
      <FieldProblem v-if="sendProblem || saveProblem" :text="sendProblem || saveProblem" />
      <button type="submit" class="btn btn-primary h-11 w-fit rounded-[14px]" :disabled="!canSend || !email">
        <BusyLabel :busy="isSending" :label="$t('email.account.sendCode')" :busy-label="$t('email.start.sending')" />
      </button>
    </form>
    <TurnstileBox ref="turnstile" :site-key="siteKey" @token="onToken" />
    <button type="button" class="w-fit text-[14px] text-muted" @click="emit('cancel')">
      {{ $t('email.account.cancel') }}
    </button>
  </div>
</template>
