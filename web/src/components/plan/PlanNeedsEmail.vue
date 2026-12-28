<script setup lang="ts">
// The Paket page without an email on the account (D135): a paid plan needs one, for payment
// news and reminders, so the step adds it right here with Account's own form (EmailChange),
// then the page reads Ava again and shows the sign-up. While email sign-in is off (no
// `siteKey`), no code can be sent, so it says so and leads home.
import { ref } from 'vue'
import { signInWays } from '@/lib/emailSignin'
import { failureMessage } from '@/lib/failure'
import EmailChange from '../account/EmailChange.vue'
import ProblemNote from '../ui/ProblemNote.vue'

defineProps<{ siteKey: string | null }>()
defineEmits<{ saved: [] }>()
const noticeVersion = ref<number | null>(null) // the email clause's version, read when opened
const problem = ref('')

async function open(): Promise<void> {
  problem.value = ''
  try {
    noticeVersion.value = (await signInWays()).email_notice_version
  } catch (error) {
    problem.value = failureMessage(error)
  }
}
</script>

<template>
  <section class="card flex flex-col gap-3.5 rounded-3xl p-[18px] md:p-6" data-test="plan-step-needs_email">
    <h2 class="m-0 text-xl">{{ $t('plan.needsEmail.title') }}</h2>
    <p class="m-0 text-[15px]">{{ siteKey ? $t('plan.needsEmail.note') : $t('plan.needsEmail.notYet') }}</p>
    <ProblemNote v-if="problem" :text="problem" />
    <EmailChange
      v-if="siteKey && noticeVersion !== null"
      :site-key="siteKey"
      :notice-version="noticeVersion"
      @saved="$emit('saved')"
      @cancel="noticeVersion = null"
    />
    <button
      v-else-if="siteKey"
      type="button"
      class="btn btn-primary w-full md:w-fit"
      data-test="plan-add-email"
      @click="open"
    >
      {{ $t('plan.needsEmail.add') }}
    </button>
    <RouterLink v-else to="/" class="btn btn-quiet w-fit no-underline">{{ $t('plan.home') }}</RouterLink>
  </section>
</template>
