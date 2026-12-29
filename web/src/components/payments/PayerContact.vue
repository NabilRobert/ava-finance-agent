<script setup lang="ts">
// How the admin reaches a payer (D153), under their name in Pembayaran: the number they gave,
// "Chat di WhatsApp" and Salin. The link opens the admin's own WhatsApp; Yosan sends nothing.
// The number may be a plain phone, for which wa.me says it isn't on WhatsApp: Salin is for that.
import { computed } from 'vue'
import CopyButton from '../ui/CopyButton.vue'

const props = defineProps<{ number: string | null }>() // as +62…; null: none given
const WHATSAPP_CHAT = 'https://wa.me/' // then the number without its "+"
const chatLink = computed(() => WHATSAPP_CHAT + (props.number ?? '').replace('+', ''))
</script>

<template>
  <span v-if="number === null" class="text-[13px] text-muted" data-test="payer-no-number">{{
    $t('payments.contact.none')
  }}</span>
  <span v-else class="flex flex-wrap items-center gap-x-3 gap-y-1.5">
    <span class="text-sm tabular-nums break-words" data-test="payer-number">{{ number }}</span>
    <a
      :href="chatLink"
      target="_blank"
      rel="noopener noreferrer"
      class="btn btn-quiet btn-sm no-underline"
      data-test="payer-whatsapp"
      >{{ $t('payments.contact.whatsApp') }}</a
    >
    <CopyButton
      :text="number"
      :label="$t('payments.contact.copy')"
      :copied-label="$t('payments.contact.copied')"
      :aria-label="$t('payments.contact.copyLabel')"
    />
  </span>
</template>
