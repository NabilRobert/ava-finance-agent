<script setup lang="ts">
// Removing the account's email (D92): a confirm, then the email and its password go. Like a
// password change, every other browser is signed out and this one gets a fresh session.
// The card shows it only when Telegram or WhatsApp is another way in.
import { setCsrfToken } from '@/lib/api'
import { useBusyAction } from '@/lib/busyAction'
import { removeEmail } from '@/lib/emailSignin'
import ConfirmBox from '../ui/ConfirmBox.vue'
import ProblemNote from '../ui/ProblemNote.vue'

const emit = defineEmits<{ removed: []; cancel: [] }>()
const { isBusy, problem, run } = useBusyAction()

async function confirmRemove(): Promise<void> {
  if (await run(async () => setCsrfToken((await removeEmail()).csrf_token))) emit('removed')
}
</script>

<template>
  <div class="flex flex-col gap-2 pt-1" data-test="email-remove">
    <ConfirmBox
      :message="$t('email.account.removeEmailConfirm')"
      :confirm-label="$t('email.account.removeEmailYes')"
      :busy="isBusy"
      @confirm="confirmRemove"
      @cancel="emit('cancel')"
    />
    <ProblemNote v-if="problem" :text="problem" />
  </div>
</template>
