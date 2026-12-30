<script setup lang="ts">
// What Sign in shows when it proved who someone is but found no account (the Sign in /
// Create choice: Sign in never creates one). It serves the email code page (EmailCode) and
// the Sign in way's Telegram button (SignIn). The server opened nothing; it kept the proof a
// few minutes, so Create an account needs no second code or login. Each page passes its
// words, its own sign-up call and what the other way out is called, under its own layout.
import { ref } from 'vue'
import { ApiError } from '@/lib/api'
import { emailFailureMessage, GONE } from '@/lib/emailSignin'
import BusyLabel from '../ui/BusyLabel.vue'
import FieldProblem from '../ui/FieldProblem.vue'
import GateNote from './GateNote.vue'
import SignUpPrice from './SignUpPrice.vue'

const props = defineProps<{
  text: string // who wasn't found: the address, or Telegram
  otherLabel: string // the way out: another email, or back to Sign in
  signUp: () => Promise<unknown> // the sign-up with the kept proof; 410 once its time ran out
}>()
// gone: the kept proof ran out of time (410), so the page goes back a step instead.
const emit = defineEmits<{ 'signed-in': []; other: []; gone: [] }>()
const isCreating = ref(false)
const problem = ref('') // empty until a Create fails for a reason other than the time

// On success the button keeps its busy label until the app swaps this page out.
async function create(): Promise<void> {
  if (isCreating.value) return
  isCreating.value = true
  problem.value = ''
  try {
    await props.signUp()
    emit('signed-in')
  } catch (error) {
    isCreating.value = false
    if (error instanceof ApiError && error.status === GONE) emit('gone')
    else problem.value = emailFailureMessage(error)
  }
}
</script>

<template>
  <GateNote kind="no-account" :text="text" data-test="no-account" />
  <SignUpPrice />
  <!-- email.way.create, not createWithEmail: the same words, and Telegram's page uses this too -->
  <button type="button" class="btn btn-primary" :disabled="isCreating" data-test="no-account-create" @click="create">
    <BusyLabel :busy="isCreating" :label="$t('email.way.create')" :busy-label="$t('loading.signingIn')" />
  </button>
  <FieldProblem v-if="problem" :text="problem" />
  <button
    type="button"
    class="btn btn-quiet"
    :disabled="isCreating"
    data-test="no-account-other"
    @click="emit('other')"
  >
    {{ otherLabel }}
  </button>
</template>
