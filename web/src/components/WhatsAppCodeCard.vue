<script setup lang="ts">
// A WhatsApp connect code as both places that make one show it (D71, D87): Account's WhatsApp
// row and a web sign-up's first-chat step. The wa.me link opens Yosan's chat with the code
// typed in; on a computer the link is also a QR code, since WhatsApp lives on the phone; and
// the message and number are there for typing by hand.
import type { ConnectCode } from '@/lib/whatsapp'
import QrCode from './QrCode.vue'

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
    <template v-if="!isPhone">
      <QrCode :text="code.link" :label="$t('whatsapp.qrLabel')" />
      <span class="text-[13px] leading-[1.45] text-muted">{{ $t('whatsapp.scan') }}</span>
    </template>
    <span class="text-[13px] leading-[1.45] text-muted">{{
      $t('whatsapp.byHand', { message: code.message, number: `+${code.number}`, minutes: code.minutes })
    }}</span>
    <span class="text-[13px] leading-[1.45] text-muted">{{ $t('whatsapp.waiting') }}</span>
  </div>
</template>
