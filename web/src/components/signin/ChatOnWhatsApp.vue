<script setup lang="ts">
// "Chat on WhatsApp" for someone new, on the sign-in page's first screen and the public About:
// it opens Yosan's chat with a greeting typed in (lib/whatsapp.ts: useWhatsAppLinks), where
// they can sign up in the chat itself (D89), with no number to save. The parent shows it only
// while Yosan has a WhatsApp number. It only opens a chat the person starts: Yosan still never
// writes first (W1). A plain https link in a new tab, no window.open or intent:// tricks, so
// Telegram's in-app browser and Samsung Internet hand it to WhatsApp, and with no WhatsApp
// installed wa.me shows its own page. A short screen drops the full note to keep the page's fit.
// `note`: the sign-in page's one line (bug 162), kept on a short phone too, so someone new
// there reads that they sign up in the chat (a short desktop, 800x600, has no room for it);
// else the full note, which also says to send "web" for a sign-in link.
import { MessageCircle } from 'lucide-vue-next'

defineProps<{ link: string; note?: string }>()
</script>

<template>
  <div class="flex min-w-0 flex-col gap-1.5" data-test="chat-on-whatsapp">
    <a :href="link" target="_blank" rel="noopener noreferrer" class="btn btn-quiet no-underline" data-test="chat-link">
      <MessageCircle class="size-5" aria-hidden="true" />{{ $t('whatsapp.chat.button') }}
    </a>
    <span class="text-sm leading-normal text-pretty text-muted" :class="note ? 'short:md:hidden' : 'short:hidden'">{{
      note ?? $t('whatsapp.chat.note')
    }}</span>
  </div>
</template>
