<script setup lang="ts">
// Paket (D135): the person's plan and what it has used, their request for Pribadi one step at
// a time, what Pribadi has and costs with its lengths and Daftar (or Perpanjang) right under
// it (none of it for a test user, who pays nothing), the number the operator may reach them on (D153), the refund line, and their own payments (Riwayat pembayaran), read again with the
// rest. It is in the menu only while plans are on (lib/pages.ts); if Ava still says they're off (a 404), the page goes home. Everything shown
// comes from Ava (lib/planPage.ts), and each action reads it again.
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { emailSiteKeyOf } from '@/lib/emailSignin'
import { formatMoney } from '@/lib/money'
import { dayWithYear } from '@/lib/month'
import { useOwnPayments } from '@/lib/ownPayments'
import { lengthText, planStep, showsContactNumber } from '@/lib/plan'
import { usePlanPage } from '@/lib/planPage'
import type { Lang } from '@/lib/preferences'
import { canReport } from '@/lib/reports'
import { usePhoneScreen } from '@/lib/screen'
import { session } from '@/lib/session'
import { readWhatsApp } from '@/lib/whatsapp'
import ContactNumberCard from '@/components/plan/ContactNumberCard.vue'
import PaymentHistory from '@/components/plan/PaymentHistory.vue'
import PlanOffers from '@/components/plan/PlanOffers.vue'
import PlanRequestStep from '@/components/plan/PlanRequestStep.vue'
import PlanSignUp from '@/components/plan/PlanSignUp.vue'
import PlanStanding from '@/components/plan/PlanStanding.vue'
import HelpContact from '@/components/ui/HelpContact.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import NoteBox from '@/components/ui/NoteBox.vue'
import StatusToast from '@/components/ui/StatusToast.vue'

const { t, locale } = useI18n()
const router = useRouter()
const isPhone = usePhoneScreen()
const page = usePlanPage()
const { summary, view, hasFailed, isOff, isBusy, done, unsentProof } = page
const whatsAppChat = ref<string | null>(null)
const history = useOwnPayments()
const paidNow = computed(
  () => history.items.value.find((payment) => payment.state === 'active' && payment.standing === 'active') ?? null,
)

const isFrozen = computed(() => session.me?.is_frozen === true)
const isTestUser = computed(() => summary.value?.is_test_user === true)
const step = computed(() => (view.value ? planStep(view.value, isFrozen.value, isTestUser.value) : null))
const offerOf = (name: string) => summary.value?.plans.find((plan) => plan.name === name) ?? null
const ownLimits = computed(() => offerOf(summary.value?.plan ?? '')?.limits ?? null)
const problems = computed(() => ({
  proof: page.problemFor('proof'),
  activate: page.problemFor('activate'),
  cancel: page.problemFor('cancel'),
}))
const doneText = computed(() => {
  if (done.value === 'proof') return t('plan.proof.sent')
  if (done.value === 'cancelled') return t('plan.cancel.done')
  const endsOn = summary.value?.ends_on
  if (done.value === 'activated' && endsOn)
    return t('plan.activated', { date: dayWithYear(endsOn, locale.value as Lang) })
  return ''
})

// Daftar without a contact number asks for one first (D153), where Daftar was. PlanSignUp stays
// mounted behind it, so the way back finds the same length picked.
const waitingMonths = ref<number | null>(null) // the length pressed; null: no sign-up waits
const waitingFor = computed(() => {
  const choice = view.value?.choices.find((offered) => offered.months === waitingMonths.value)
  if (!choice) return ''
  const amount = formatMoney(choice.amount_minor, choice.currency)
  return t('plan.contactNumber.waitingFor', { length: lengthText(choice.months), amount })
})

// Daftar sits far down a phone's page and the step it opens is at the top, so the page goes
// there (bug 300); also when Ava says a request was already open, as Daftar is gone then too.
const requestStep = ref<InstanceType<typeof PlanRequestStep> | null>(null)
async function openRequest(months: number): Promise<boolean> {
  const isOpened = await page.signUp(months)
  await nextTick()
  if (step.value !== 'choose') requestStep.value?.bringIntoView()
  return isOpened
}

function signUp(months: number): void {
  if (view.value?.contact_number === null) waitingMonths.value = months
  else void openRequest(months)
}

// The number is saved: on with the length they had pressed. A sign-up that fails says why
// beside Daftar, and the page reads Ava again, so it knows the number is there.
async function goOn(): Promise<void> {
  const months = waitingMonths.value
  waitingMonths.value = null
  if (months !== null && !(await openRequest(months))) await page.load()
}

// Each action reads Ava again (a new view), and the history with it: a proof sent shows there.
watch(view, () => void history.load())

watch(isOff, (off) => {
  if (off) void router.replace('/')
})

onMounted(async () => {
  void page.load()
  // The code goes in on WhatsApp only (D140: Telegram takes no payment), so the chat is
  // offered only to someone whose WhatsApp is connected; anyone else has Aktifkan.
  try {
    const whatsApp = await readWhatsApp()
    whatsAppChat.value = whatsApp.connected_at ? whatsApp.chat_link : null
  } catch {
    whatsAppChat.value = null
  }
})
</script>

<template>
  <ErrorState v-if="hasFailed" :title="$t('plan.loadFailed')" :note="$t('plan.loadFailedNote')" @retry="page.load" />
  <LoadingBlock v-else-if="!summary || !view || !step" kind="card" />
  <div v-else class="grid grid-cols-1 items-start gap-[18px] md:gap-7 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
    <div class="flex flex-col gap-[18px] md:gap-7">
      <PlanStanding :plan="summary" :limits="ownLimits" :paid="paidNow" />
      <StatusToast v-if="doneText" :text="doneText" />
      <PlanRequestStep
        ref="requestStep"
        :step="step"
        :request="view.request"
        :pay-to="view.pay_to"
        :today="summary"
        :check-days="summary.payment_check_working_days"
        :busy="isBusy"
        :problems="problems"
        :can-retry-proof="unsentProof !== null"
        :whats-app-chat="whatsAppChat"
        :has-only-whats-app="session.me?.has_only_whatsapp === true"
        :site-key="emailSiteKeyOf(session.me)"
        :is-phone="isPhone"
        @send="page.send"
        @retry="page.retryProof"
        @activate="page.activate"
        @cancel="page.cancel"
        @email-saved="page.load"
        @username-saved="page.load"
      />
      <HelpContact :email="session.me?.support_email" :names-lapor="canReport(session.me)" />
      <ContactNumberCard
        v-if="waitingMonths === null && showsContactNumber(view, step, summary)"
        :number="view.contact_number"
        :suggestion="view.suggested_number"
        :can-remove="view.can_remove_number"
        :waiting-for="null"
        @changed="page.load"
      />
    </div>
    <div v-if="step !== 'nothing_to_pay'" class="flex flex-col gap-[18px] md:gap-7">
      <PlanOffers :plans="summary.plans">
        <template #offer>
          <ContactNumberCard
            v-if="step === 'choose' && waitingMonths !== null"
            :number="null"
            :suggestion="view.suggested_number"
            :can-remove="false"
            :waiting-for="waitingFor"
            @changed="goOn"
            @back="waitingMonths = null"
          />
          <PlanSignUp
            v-if="step === 'choose' && view.choices.length"
            v-show="waitingMonths === null"
            :choices="view.choices"
            :today="summary"
            :busy="isBusy"
            :problem="page.problemFor('sign-up')"
            @sign-up="signUp"
          />
        </template>
      </PlanOffers>
      <NoteBox kind="info" :text="$t('plan.refund', { days: summary.money_back_working_days })" />
    </div>
    <PaymentHistory
      class="xl:col-span-2"
      :items="history.items.value"
      :has-more="history.next.value !== null"
      :is-loading="history.isLoading.value"
      :has-failed="history.hasFailed.value"
      @more="history.load(true)"
      @retry="history.retry"
    />
  </div>
</template>
