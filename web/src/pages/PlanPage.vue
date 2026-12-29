<script setup lang="ts">
// Paket (D135): the person's plan and what it has used, their request for Pribadi one step at
// a time, Gratis beside Pribadi with Pribadi's lengths and Daftar (or Perpanjang) right under
// them, the number the operator may reach them on (D153), the refund line, and their own payments (Riwayat pembayaran), read again with the
// rest. It is in the menu only while plans are on (lib/pages.ts); if Ava still says they're off (a 404), the page goes home. Everything shown
// comes from Ava (lib/planPage.ts), and each action reads it again.
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { emailSiteKeyOf } from '@/lib/emailSignin'
import { dayWithYear } from '@/lib/month'
import { useOwnPayments } from '@/lib/ownPayments'
import { planStep, showsContactNumber } from '@/lib/plan'
import { usePlanPage } from '@/lib/planPage'
import type { Lang } from '@/lib/preferences'
import { usePhoneScreen } from '@/lib/screen'
import { session } from '@/lib/session'
import { readWhatsApp } from '@/lib/whatsapp'
import ContactNumberCard from '@/components/plan/ContactNumberCard.vue'
import PaymentHistory from '@/components/plan/PaymentHistory.vue'
import PlanCompare from '@/components/plan/PlanCompare.vue'
import PlanRequestStep from '@/components/plan/PlanRequestStep.vue'
import PlanSignUp from '@/components/plan/PlanSignUp.vue'
import PlanStanding from '@/components/plan/PlanStanding.vue'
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

const step = computed(() => (view.value ? planStep(view.value, session.me?.is_frozen === true) : null))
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
        :step="step"
        :request="view.request"
        :pay-to="view.pay_to"
        :today="summary"
        :check-days="summary.payment_check_working_days"
        :busy="isBusy"
        :problems="problems"
        :can-retry-proof="unsentProof !== null"
        :whats-app-chat="whatsAppChat"
        :site-key="emailSiteKeyOf(session.me)"
        :is-phone="isPhone"
        @send="page.send"
        @retry="page.retryProof"
        @activate="page.activate"
        @cancel="page.cancel"
        @email-saved="page.load"
        @username-saved="page.load"
      />
      <ContactNumberCard
        v-if="showsContactNumber(view, step)"
        :number="view.contact_number"
        :suggestion="view.suggested_number"
        :can-remove="view.can_remove_number"
        :is-step="step === 'needs_contact_number'"
        :is-frozen="step === 'frozen'"
        @changed="page.load"
      />
    </div>
    <div class="flex flex-col gap-[18px] md:gap-7">
      <PlanCompare :plans="summary.plans" :current="summary.plan">
        <template #offer>
          <PlanSignUp
            v-if="step === 'choose' && view.choices.length"
            :choices="view.choices"
            :today="summary"
            :busy="isBusy"
            :problem="page.problemFor('sign-up')"
            @sign-up="page.signUp"
          />
        </template>
      </PlanCompare>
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
