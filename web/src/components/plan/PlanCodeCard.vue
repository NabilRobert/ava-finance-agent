<script setup lang="ts">
// The approved step's code (D135): "Salin pesan ini, lalu kirim ke Yosan di WhatsApp atau
// Telegram:" over "PAKET 12345", and Salin copies the whole message, not only the digits.
// WhatsApp opens with the message typed in (WhatsAppCodeCard, with a QR on a computer);
// Telegram opens Yosan's chat, where it is pasted. Aktifkan starts the plan right here, and
// without either the plan starts by itself on `startsBy`. Either chat link is left out while
// Yosan has no number or bot for it.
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
  whatsAppChat: string | null // Yosan's plain wa.me link; null: no WhatsApp number
  botUsername: string | null // null: no Telegram bot here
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
    <p class="m-0 text-[15px]">{{ $t('plan.approved.copyThis') }}</p>
    <div class="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-sunk p-3.5">
      <span class="font-display text-[26px] tracking-wide select-all" data-test="plan-code-message">{{ message }}</span>
      <CopyButton :text="message" :label="$t('plan.approved.copy')" :copied-label="$t('plan.approved.copied')" />
    </div>
    <WhatsAppCodeCard v-if="whatsApp" :code="whatsApp" :is-phone="isPhone" :steps="whatsAppSteps" :by-hand="byHand" />
    <a
      v-if="botUsername"
      :href="`https://t.me/${botUsername}`"
      target="_blank"
      rel="noopener noreferrer"
      class="btn btn-quiet no-underline"
      :class="isPhone ? 'w-full' : 'w-fit'"
      data-test="plan-open-telegram"
      >{{ $t('plan.approved.openTelegram') }}</a
    >
    <div class="flex flex-col gap-2 border-t border-line pt-3.5">
      <span class="text-sm text-muted">{{ $t('plan.approved.or') }}</span>
      <ProblemNote v-if="problem" :text="problem" />
      <button
        type="button"
        class="btn btn-quiet"
        :class="isPhone ? 'w-full' : 'w-fit'"
        :disabled="busy"
        data-test="plan-activate"
        @click="$emit('activate')"
      >
        <BusyLabel :busy="busy" :label="$t('plan.approved.activate')" :busy-label="$t('plan.approved.activating')" />
      </button>
      <span v-if="startsBy" class="text-[13px] text-muted" data-test="plan-starts-by">{{ startsBy }}</span>
    </div>
  </div>
</template>
