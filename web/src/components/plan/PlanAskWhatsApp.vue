<script setup lang="ts">
// "Sudah bayar" on WhatsApp (D160): Yosan can't write first there, so someone whose only chat
// it is asks, and code answers with the state of their payment. The button opens Yosan's chat
// with the words typed in, as the code card does (WhatsAppCodeCard: a QR on a computer).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { messageTo } from '@/lib/whatsapp'
import WhatsAppCodeCard from '../signin/WhatsAppCodeCard.vue'

// The chat reads these words in every language (src/ava/parsing/payment_words.py).
const PAID_WORDS = 'sudah bayar'

const props = defineProps<{ chatLink: string; isPhone: boolean }>()
const { t } = useI18n()
const message = computed(() => messageTo(props.chatLink, PAID_WORDS))
const steps = computed(() => [t('whatsapp.steps.open'), t('whatsapp.steps.send')])
const byHand = computed(() =>
  t('plan.approved.byHand', { message: message.value.message, number: `+${message.value.number}` }),
)
</script>

<template>
  <div class="flex flex-col gap-3" data-test="plan-ask-whatsapp">
    <p class="m-0 text-[15px] leading-normal">{{ $t('plan.proofSent.askYosan', { message: PAID_WORDS }) }}</p>
    <WhatsAppCodeCard :code="message" :is-phone="isPhone" :steps="steps" :by-hand="byHand" />
  </div>
</template>
