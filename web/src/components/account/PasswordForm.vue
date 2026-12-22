<script setup lang="ts">
// Account's password form (board Account "Masuk & keamanan"; D74). The minimum length comes
// from the server, and the password is checked here before it is sent (lib/signinSchemas.ts,
// D93): too short or too long says so and sends nothing. Saving signs
// every other browser out; this one gets a fresh session, so its new CSRF token is kept.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { setCsrfToken } from '@/lib/api'
import { useBusyAction } from '@/lib/busyAction'
import { emailFailureMessage, savePassword } from '@/lib/emailSignin'
import { checkForm, newPasswordForm, problemWords, type CheckProblem } from '@/lib/signinSchemas'
import BusyLabel from '../ui/BusyLabel.vue'
import NoteBox from '../ui/NoteBox.vue'
import PasswordField from '../ui/PasswordField.vue'

const props = defineProps<{ minLength: number }>()
const emit = defineEmits<{ saved: []; cancel: [] }>()
const { t } = useI18n()
const password = ref('')
const passwordCheck = ref<CheckProblem>() // undefined while the password passes its check
const { isBusy, problem, run } = useBusyAction(emailFailureMessage)
const error = computed(() => problemWords(t, passwordCheck.value, { minLength: props.minLength }) || problem.value)

async function save(): Promise<void> {
  const checked = checkForm(newPasswordForm(props.minLength), { password: password.value })
  passwordCheck.value = checked.isValid ? undefined : checked.problems.password
  if (!checked.isValid || isBusy.value) return
  const typed = checked.values.password
  const isSaved = await run(async () => setCsrfToken((await savePassword(typed)).csrf_token))
  if (isSaved) emit('saved')
}
</script>

<template>
  <form class="flex flex-col gap-3 pt-1" data-test="password-form" @submit.prevent="save">
    <PasswordField
      v-model="password"
      is-new
      :label="$t('email.password.newLabel')"
      :hint="$t('email.password.hint', { min: minLength })"
      :error="error || undefined"
      :disabled="isBusy"
    />
    <NoteBox kind="info" :text="$t('email.account.passwordNote')" />
    <div class="flex gap-2.5">
      <button type="submit" class="btn btn-primary h-11 rounded-[14px]" :disabled="!password || isBusy">
        <BusyLabel :busy="isBusy" :label="$t('email.account.save')" :busy-label="$t('loading.saving')" />
      </button>
      <button type="button" class="btn btn-quiet h-11 rounded-[14px]" :disabled="isBusy" @click="emit('cancel')">
        {{ $t('email.account.cancel') }}
      </button>
    </div>
  </form>
</template>
