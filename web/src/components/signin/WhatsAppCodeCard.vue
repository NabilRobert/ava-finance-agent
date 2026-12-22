<script setup lang="ts">
// A WhatsApp connect code as both places that make one show it (D71, D87): Account's WhatsApp
// row and a web sign-up's first-chat step. The wa.me link opens Yosan's chat with the code
// typed in; on a computer the link is also a QR code, since WhatsApp lives on the phone; and
// the message and number are there for typing by hand. The QR sits beside the words, not
// above them, so the sign-up step still fits a laptop screen with no scroll.
import type { ConnectCode } from '@/lib/whatsapp'
import QrCode from '../ui/QrCode.vue'

defineProps<{ code: ConnectCode; isPhone: boolean }>()
</script>

<template>
  <div class="flex flex-col gap-2 rounded-xl border border-line bg-sunk p-3" data-test="whatsapp-code">
    <a
      :href="code.link"
      target="_blank"
      rel="noopener noreferrer"
      class="btn btn-sm btn-primary w-fit no-underline"
      data-test="whatsapp-link"
      >{{ $t('whatsapp.open') }}</a
    >
    <div class="flex items-start gap-3">
      <QrCode v-if="!isPhone" class="shrink-0" :text="code.link" :label="$t('whatsapp.qrLabel')" />
      <div class="flex min-w-0 flex-col gap-2 text-[13px] leading-[1.45] text-muted">
        <span v-if="!isPhone">{{ $t('whatsapp.scan') }}</span>
        <span>{{
          $t('whatsapp.byHand', { message: code.message, number: `+${code.number}`, minutes: code.minutes })
        }}</span>
        <span>{{ $t('whatsapp.waiting') }}</span>
      </div>
    </div>
  </div>
</template>
