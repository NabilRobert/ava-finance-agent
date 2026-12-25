<script setup lang="ts">
// The way out of Connect Telegram (bug 111): a web sign-up waiting for its first chat can sign
// out, keeping the sign-up to carry on later with the same email, or cancel it, which frees
// the email at once (for a fresh start, or to add it to another account) and can't be undone.
// Either way the session ends; the parent then reloads it, which shows sign-in. The buttons
// come before the words that explain them, so they stay on a small phone's screen (bug 115).
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { UNCONNECTED_DAYS } from '@/lib/emailSignin'
import { cancelSignUp, signOut } from '@/lib/session'
import ConfirmBox from '../ui/ConfirmBox.vue'

const emit = defineEmits<{ left: [] }>()
const { t } = useI18n()
const isConfirming = ref(false)
const isBusy = ref(false)
const problem = ref('')

async function leave(action: () => Promise<void>, failed: string): Promise<void> {
  isBusy.value = true
  problem.value = ''
  try {
    await action()
  } catch {
    problem.value = failed
    return
  } finally {
    isBusy.value = false
  }
  emit('left')
}
</script>

<template>
  <div class="flex flex-col gap-2.5 border-t border-line pt-3.5" data-test="connect-leave">
    <ConfirmBox
      v-if="isConfirming"
      :message="t('email.connect.leave.cancelConfirm')"
      :confirm-label="t('email.connect.leave.cancel')"
      :busy="isBusy"
      @confirm="leave(cancelSignUp, t('email.connect.leave.cancelFailed'))"
      @cancel="isConfirming = false"
    />
    <!-- wraps: Indonesian's longer labels with a phone's larger text outgrow one row -->
    <div v-else class="flex flex-wrap gap-2.5">
      <button
        type="button"
        class="btn btn-sm btn-quiet flex-1"
        :disabled="isBusy"
        data-test="sign-out"
        @click="leave(signOut, t('email.connect.leave.signOutFailed'))"
      >
        {{ t('email.connect.leave.signOut') }}
      </button>
      <button type="button" class="btn btn-sm btn-quiet flex-1" data-test="cancel-signup" @click="isConfirming = true">
        {{ t('email.connect.leave.cancel') }}
      </button>
    </div>
    <p class="m-0 text-[13px] leading-[1.45] text-muted" data-test="leave-note">
      {{ t('email.connect.leave.note', { days: UNCONNECTED_DAYS }) }}
    </p>
    <p v-if="problem" class="m-0 text-[13px] text-neg" role="alert">{{ problem }}</p>
  </div>
</template>
