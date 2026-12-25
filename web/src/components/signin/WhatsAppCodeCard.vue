<script setup lang="ts">
// A WhatsApp connect code as both places that make one show it (D71, D87): Account's WhatsApp
// row and a web sign-up's first-chat step. The wa.me link opens Yosan's chat with the code
// typed in, so nobody has to save the number: on a phone it leads, large and full width, with
// three numbered steps under it (open, send, reply YA). On a computer the link is also a QR
// code, since WhatsApp lives on the phone; and the message and number stay last, for typing by
// hand. The QR sits beside the words, not above them, so the sign-up step still fits a laptop
// screen with no scroll. Both places take the card away when the code runs out and offer a new
// one, so step 3 names the minutes rather than promising the page will always notice.
// A plain https link in a new tab: Telegram's in-app browser and Samsung Internet hand wa.me
// to WhatsApp, and with no WhatsApp installed, wa.me shows its own page.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ConnectCode } from '@/lib/whatsapp'
import QrCode from '../ui/QrCode.vue'
import StepList from '../ui/StepList.vue'

const props = defineProps<{ code: ConnectCode; isPhone: boolean }>()
const { t } = useI18n()

const steps = computed(() => [
  { title: t('whatsapp.steps.open') },
  { title: t('whatsapp.steps.send') },
  { title: t('whatsapp.steps.reply', { minutes: props.code.minutes }) },
])
</script>

<template>
  <div class="flex min-w-0 flex-col gap-3 rounded-xl border border-line bg-sunk p-3" data-test="whatsapp-code">
    <a
      :href="code.link"
      target="_blank"
      rel="noopener noreferrer"
      class="btn btn-primary no-underline"
      :class="isPhone ? 'w-full' : 'btn-sm w-fit'"
      data-test="whatsapp-link"
      >{{ $t('whatsapp.open') }}</a
    >
    <StepList :steps="steps" plain data-test="whatsapp-steps" />
    <div class="flex items-start gap-3">
      <QrCode v-if="!isPhone" class="shrink-0" :text="code.link" :label="$t('whatsapp.qrLabel')" />
      <div class="flex min-w-0 flex-col gap-2 text-[13px] leading-[1.45] text-muted">
        <span v-if="!isPhone">{{ $t('whatsapp.scan') }}</span>
        <span data-test="whatsapp-by-hand">{{
          $t('whatsapp.byHand', { message: code.message, number: `+${code.number}`, minutes: code.minutes })
        }}</span>
      </div>
    </div>
  </div>
</template>
