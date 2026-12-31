<script setup lang="ts">
// The Paket page's request card (D135): one step at a time, each with one clear next action and
// a way back. No email: add one here (EmailChange), then sign up. No Yosan username, which
// comes after the email as Ava's sign-up asks: choose one here (PlanNeedsUsername), then sign
// up. Paying not available: say so.
// Choose: nothing here, as the lengths and Daftar sit under the plan (PlanSignUp, which the
// page puts there); nor for a test user with nothing to pay. Waiting for payment: the steps, where to pay, the proof upload,
// and cancel. Proof sent: "1-2 hari kerja", another proof, cancel. Rejected: the reason and a
// new proof. Approved: the code (PlanCodeCard). Frozen: look and cancel only. The page reads
// Ava again after each action and hands the step back down. Yosan can't write first on WhatsApp,
// so someone with no other chat gets "sudah bayar" to send once a proof is in (D160).
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayWithYear } from '@/lib/month'
import { formatMoney } from '@/lib/money'
import { lengthText, type PayTo, type PlanRequest, type PlanStep, type PlanToday, type WorkingDays } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import NoteBox from '../ui/NoteBox.vue'
import StepList from '../ui/StepList.vue'
import PayToCard from './PayToCard.vue'
import PlanAskWhatsApp from './PlanAskWhatsApp.vue'
import PlanCancel from './PlanCancel.vue'
import PlanCodeCard from './PlanCodeCard.vue'
import PlanNeedsEmail from './PlanNeedsEmail.vue'
import PlanNeedsUsername from './PlanNeedsUsername.vue'
import ProofUpload from './ProofUpload.vue'

export interface StepProblems {
  proof: string
  activate: string
  cancel: string
}

const props = defineProps<{
  step: PlanStep
  request: PlanRequest | null
  payTo: PayTo | null
  today: PlanToday
  checkDays: WorkingDays // how long a proof's check usually takes, from Ava
  busy: boolean
  problems: StepProblems
  canRetryProof: boolean
  whatsAppChat: string | null
  hasOnlyWhatsApp: boolean // no Telegram, so no news reaches them until they write
  siteKey: string | null
  isPhone: boolean
}>()
defineEmits<{
  send: [file: File]
  retry: []
  activate: []
  cancel: []
  'email-saved': []
  'username-saved': []
}>()
const { t, locale } = useI18n()

const HEADINGS: Partial<Record<PlanStep, string>> = {
  cannot_pay: 'plan.cannotPay.title',
  waiting_payment: 'plan.waiting.title',
  proof_sent: 'plan.proofSent.title',
  rejected: 'plan.rejected.title',
  approved: 'plan.approved.title',
}
const heading = computed(() => {
  const key = HEADINGS[props.step]
  return key ? t(key) : ''
})
const headingLine = ref<HTMLElement | null>(null)
const amount = computed(() => (props.request ? formatMoney(props.request.amount_minor, props.request.currency) : ''))
const paySteps = computed(() => [
  { title: t('plan.steps.transfer', { amount: amount.value }) },
  { title: t('plan.steps.proof') },
  { title: t('plan.steps.check', { ...props.checkDays }) },
  { title: t('plan.steps.approved') },
])
const canSendProof = computed(
  () => ['waiting_payment', 'proof_sent', 'rejected'].includes(props.step) && (props.request?.proofs_left ?? 0) > 0,
)
// Cancelling is open until the payment is approved, frozen included (D102: they may cancel).
const canCancel = computed(
  () => props.request !== null && ['waiting_payment', 'proof_sent', 'rejected'].includes(props.request.state),
)
// D160: an approval opens a frozen account at once, its paid days to come (payment_waiting
// 'start'). No code and no "start now" for them: starting sooner would only cost them days.
const isOpenedByApproval = computed(() => props.today.reason === 'unpaid' && props.today.payment_waiting === 'start')
const openedNow = computed(() => {
  const request = props.request
  if (props.step !== 'approved' || !isOpenedByApproval.value) return ''
  if (!request?.starts_by || !request.active_until) return ''
  const lang = locale.value as Lang
  return t('plan.approved.openedNow', {
    from: dayWithYear(request.starts_by, lang),
    to: dayWithYear(request.active_until, lang),
  })
})
// The approval is enough (bug 172, D160): the plan runs by itself to its new end, and nobody
// has to send the code.
const carriesOn = computed(() => {
  const until = props.request?.active_until
  if (props.step !== 'approved' || !until || openedNow.value) return ''
  return t('plan.approved.carriesOn', { date: dayWithYear(until, locale.value as Lang) })
})
const asksOnWhatsApp = computed(() => props.hasOnlyWhatsApp && props.whatsAppChat !== null)
const proofNote = computed(() =>
  t(asksOnWhatsApp.value ? 'plan.proofSent.noteWhatsApp' : 'plan.proofSent.note', { ...props.checkDays }),
)
const proofFor = computed(() => {
  const months = props.request?.months ?? 0
  return t('plan.proof.check.forWhat', { amount: amount.value, length: lengthText(months) })
})
const proofLabel = computed(() => (props.step === 'waiting_payment' ? t('plan.proof.upload') : t('plan.proof.addMore')))

// For a step that came from a press elsewhere on the page: read out from its heading, with
// what to do under it on screen.
function bringIntoView(): void {
  headingLine.value?.focus({ preventScroll: true })
  headingLine.value?.scrollIntoView?.({ block: 'start' }) // ?. : jsdom has no scrollIntoView
}
defineExpose({ bringIntoView })
</script>

<template>
  <PlanNeedsEmail v-if="step === 'needs_email'" :site-key="siteKey" @saved="$emit('email-saved')" />
  <PlanNeedsUsername v-else-if="step === 'needs_username'" @saved="$emit('username-saved')" />
  <section
    v-else-if="step !== 'choose' && step !== 'nothing_to_pay'"
    class="card flex flex-col gap-3.5 rounded-3xl p-[18px] md:p-6"
    :data-test="`plan-step-${step}`"
  >
    <h2 v-if="heading" ref="headingLine" tabindex="-1" class="m-0 scroll-mt-6 text-xl outline-none">{{ heading }}</h2>
    <NoteBox v-if="step === 'frozen'" kind="lock" :text="$t('plan.frozen')" />
    <p v-else-if="step === 'cannot_pay'" class="m-0 text-[15px]">{{ $t('plan.cannotPay.note') }}</p>
    <template v-if="step === 'waiting_payment' && request">
      <p class="m-0 text-[15px]">{{ $t('plan.waiting.note', { length: lengthText(request.months) }) }}</p>
      <StepList :steps="paySteps" plain />
      <PayToCard v-if="payTo" :pay-to="payTo" :amount="{ minor: request.amount_minor, currency: request.currency }" />
    </template>
    <template v-else-if="step === 'proof_sent'">
      <NoteBox kind="clock" :text="proofNote" />
      <PlanAskWhatsApp v-if="asksOnWhatsApp && whatsAppChat" :chat-link="whatsAppChat" :is-phone="isPhone" />
    </template>
    <template v-else-if="step === 'rejected' && request">
      <NoteBox kind="alert" warn :text="$t('plan.rejected.reason', { reason: request.reject_reason ?? '' })" />
      <p class="m-0 text-[15px]">{{ $t('plan.rejected.note') }}</p>
      <PayToCard v-if="payTo" :pay-to="payTo" :amount="{ minor: request.amount_minor, currency: request.currency }" />
    </template>
    <NoteBox v-if="openedNow" kind="info" :text="openedNow" data-test="plan-opened-now" />
    <NoteBox v-if="carriesOn" kind="info" :text="carriesOn" data-test="plan-carries-on" />
    <PlanCodeCard
      v-if="step === 'approved' && request?.code && !openedNow"
      :code="request.code"
      :starts-by="carriesOn ? null : request.starts_by"
      :whats-app-chat="whatsAppChat"
      :is-phone="isPhone"
      :busy="busy"
      :problem="problems.activate"
      @activate="$emit('activate')"
    />
    <ProofUpload
      v-if="canSendProof"
      :busy="busy"
      :problem="problems.proof"
      :can-retry="canRetryProof"
      :label="proofLabel"
      :for-what="proofFor"
      @send="(file) => $emit('send', file)"
      @retry="$emit('retry')"
    />
    <PlanCancel v-if="canCancel" :busy="busy" :problem="problems.cancel" @cancel="$emit('cancel')" />
    <RouterLink v-if="step === 'cannot_pay' || step === 'frozen'" to="/" class="btn btn-quiet w-fit no-underline">{{
      $t('plan.home')
    }}</RouterLink>
  </section>
</template>
