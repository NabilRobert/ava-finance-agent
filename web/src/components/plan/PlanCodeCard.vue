<script setup lang="ts">
// The approved step (D135): Aktifkan starts the plan right here, and without it the plan
// starts by itself on `startsBy`. For someone whose WhatsApp is connected, the code comes
// next as a message to send: "PAKET 12345", where Salin copies the whole message, and
// WhatsApp opens with it typed in (WhatsAppCodeCard, with a QR on a computer). Telegram takes
// no payment (D140), so it has no button here. Telegram's own messages name "Aktifkan
// sekarang": the WhatsApp session is told before that label changes.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { dayWithYear } from '@/lib/month'
import { codeMessage } from '@/lib/plan'
import type { Lang } from '@/lib/preferences'
import { withTypedText } from '@/lib/whatsapp'
import WhatsAppCodeCard, { type ChatMessage } from '../signin/WhatsAppCodeCard.vue'
import BusyLabel from '../ui/BusyLabel.vue'
import CopyButton from '../ui/CopyButton.vue'
import ProblemNote from '../ui/ProblemNote.vue'

const props = defineProps<{
  code: string
  startsBy: string | null // the day the plan starts by itself; null: Ava didn't say
  whatsAppChat: string | null // Yosan's plain wa.me link; null: their WhatsApp isn't connected
  isPhone: boolean
  busy: boolean
  problem: string
}>()
defineEmits<{ activate: [] }>()
const { t, locale } = useI18n()
const message = computed(() => codeMessage(props.code))

const whatsApp = computed<ChatMessage | null>(() => {
  if (!props.whatsAppChat) return null
  const number = new URL(props.whatsAppChat).pathname.slice(1) // https://wa.me/<number>
  return { link: withTypedText(props.whatsAppChat, message.value), message: message.value, number }
})
const whatsAppSteps = computed(() => [t('whatsapp.steps.open'), t('whatsapp.steps.send')])
const byHand = computed(() =>
  whatsApp.value ? t('plan.approved.byHand', { message: message.value, number: `+${whatsApp.value.number}` }) : '',
)
const startsBy = computed(() =>
  props.startsBy ? t('plan.approved.startsBy', { date: dayWithYear(props.startsBy, locale.value as Lang) }) : '',
)
</script>

<template>
  <div class="flex flex-col gap-3.5" data-test="plan-code">
    <div class="flex flex-col gap-2">
      <ProblemNote v-if="problem" :text="problem" />
      <button
        type="button"
        class="btn btn-primary"
        :class="isPhone ? 'w-full' : 'w-fit'"
        :disabled="busy"
        data-test="plan-activate"
        @click="$emit('activate')"
      >
        <BusyLabel :busy="busy" :label="$t('plan.approved.activate')" :busy-label="$t('plan.approved.activating')" />
      </button>
      <span v-if="startsBy" class="text-[13px] text-muted" data-test="plan-starts-by">{{ startsBy }}</span>
    </div>
    <div v-if="whatsApp" class="flex flex-col gap-3.5 border-t border-line pt-3.5" data-test="plan-code-whatsapp">
      <p class="m-0 text-[15px]">{{ $t('plan.approved.copyThis') }}</p>
      <div class="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-sunk p-3.5">
        <span class="plain-figure text-[26px] select-all" data-test="plan-code-message">{{ message }}</span>
        <CopyButton :text="message" :label="$t('plan.approved.copy')" :copied-label="$t('plan.approved.copied')" />
      </div>
      <WhatsAppCodeCard :code="whatsApp" :is-phone="isPhone" :steps="whatsAppSteps" :by-hand="byHand" />
    </div>
  </div>
</template>
