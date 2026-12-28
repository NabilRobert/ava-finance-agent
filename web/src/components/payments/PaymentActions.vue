<script setup lang="ts">
// The admin's actions on one plan request (D136): only those its state allows
// (lib/payments.ts: actionsFor), each behind its own check that says how much, from whom and
// for how long. Setujui asks "uangnya sudah masuk?" with the new last day, when Ava sends it,
// and warns when no proof was sent. Tolak takes the reason the person reads. Dikembalikan says
// they will be told, and that it leaves the plan on (D146). While one is sending, every button
// waits, so nothing is pressed twice; Ava does each once anyway.
import { shownNameLine } from '@/lib/shownNames'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayWithYear } from '@/lib/month'
import { formatMoney } from '@/lib/money'
import { MAX_REJECT_REASON_CHARS, actionsFor, hasPlanToEnd, type PaymentAction, type PaymentItem } from '@/lib/payments'
import { lengthText } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import ConfirmBox from '../ui/ConfirmBox.vue'
import NoteBox from '../ui/NoteBox.vue'

const props = defineProps<{ item: PaymentItem; busy: boolean }>()
const emit = defineEmits<{ act: [action: PaymentAction, reason: string] }>()
const { t, locale } = useI18n()
const confirming = ref<PaymentAction | null>(null)

const actions = computed(() => actionsFor(props.item.request))
const who = computed(() => {
  const { request } = props.item
  return t('payments.confirm.who', {
    amount: formatMoney(request.amount_minor, request.currency),
    who: shownNameLine(props.item),
    months: lengthText(request.months),
  })
})
const endsOn = computed(() => {
  const day = props.item.ends_on_if_approved
  if (!day) return ''
  // Only someone on Gratis waits for the code, so only their end date can come sooner.
  const words = props.item.plan_now === 'gratis' ? 'approveEndsLatest' : 'approveEnds'
  return t(`payments.confirm.${words}`, { date: dayWithYear(day, locale.value as Lang) })
})

function act(action: PaymentAction, reason: string): void {
  confirming.value = null
  emit('act', action, reason)
}

// Batalkan and Dikembalikan need nothing but the check itself.
function actOnChosen(): void {
  if (confirming.value) act(confirming.value, '')
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <ConfirmBox
      v-if="confirming === 'approve'"
      tone="go"
      :message="$t('payments.confirm.approve')"
      :confirm-label="$t('payments.confirm.approveYes')"
      :busy="busy"
      @confirm="act('approve', '')"
      @cancel="confirming = null"
    >
      <p class="m-0 text-sm break-words" data-test="confirm-who">{{ who }}</p>
      <p v-if="endsOn" class="m-0 text-sm" data-test="approve-ends">{{ endsOn }}</p>
      <NoteBox v-if="item.proofs.length === 0" kind="alert" warn :text="$t('payments.confirm.approveNoProof')" />
    </ConfirmBox>
    <ConfirmBox
      v-else-if="confirming === 'reject'"
      :message="$t('payments.confirm.reject')"
      :confirm-label="$t('payments.confirm.rejectYes')"
      :note-label="$t('payments.confirm.rejectNote')"
      :note-max="MAX_REJECT_REASON_CHARS"
      :note-too-long="$t('payments.confirm.tooLong', { n: MAX_REJECT_REASON_CHARS })"
      :busy="busy"
      @confirm="act('reject', $event)"
      @cancel="confirming = null"
    >
      <p class="m-0 text-sm break-words" data-test="confirm-who">{{ who }}</p>
    </ConfirmBox>
    <ConfirmBox
      v-else-if="confirming"
      :message="$t(`payments.confirm.${confirming}`)"
      :confirm-label="$t(`payments.confirm.${confirming}Yes`)"
      :busy="busy"
      @confirm="actOnChosen"
      @cancel="confirming = null"
    >
      <p class="m-0 text-sm break-words" data-test="confirm-who">{{ who }}</p>
      <template v-if="confirming === 'returned'">
        <p class="m-0 text-sm">{{ $t('payments.confirm.returnedTold') }}</p>
        <p v-if="hasPlanToEnd(item)" class="m-0 text-sm" data-test="returned-keeps-plan">
          {{ $t('payments.confirm.returnedKeepsPlan') }}
        </p>
      </template>
    </ConfirmBox>
    <div v-else-if="actions.length > 0" class="button-row flex-wrap">
      <button
        v-for="action in actions"
        :key="action"
        type="button"
        class="btn btn-sm"
        :class="action === 'approve' ? 'btn-primary' : 'btn-quiet'"
        :disabled="busy"
        :data-test="`payment-${action}`"
        @click="confirming = action"
      >
        {{ $t(`payments.actions.${action}`) }}
      </button>
    </div>
  </div>
</template>
