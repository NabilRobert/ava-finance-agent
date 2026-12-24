<script setup lang="ts">
// Connect Telegram without the app on this computer (bug 113): t.me's "Start chat" opens a
// tg:// address, which a laptop without Telegram can't open (Safari calls it invalid). So
// the same one-time link is offered four more ways: a QR code to scan with a phone (drawn
// in the browser by ui/QrCode.vue, never by an online service, since the link holds a
// sign-in token), Copy link, Telegram Web, and the message to send the bot by hand, which
// the bot reads as it reads the link (bot/handlers.py: on_start). The parent shows this only while the link
// works, so a new link redraws the code and an expired one hides it.
import { Check, Copy } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { isPhoneScreen } from '@/lib/screen'
import QrCode from '../ui/QrCode.vue'

const TELEGRAM_WEB = 'https://web.telegram.org/a/'

const props = defineProps<{ url: string }>()
type Copied = 'link' | 'message' | null
const copied = ref<Copied>(null)
const isPhone = isPhoneScreen() // a phone opens the link itself; a QR code is for a computer
// What the Telegram app sends the bot when the link opens it, for typing in Telegram Web.
const link = computed(() => new URL(props.url))
const startMessage = computed(() => `/start ${link.value.searchParams.get('start') ?? ''}`)
const botName = computed(() => link.value.pathname.slice(1)) // t.me/<bot>
const bot = computed(() => `@${botName.value}`)
// Telegram Web A reads a tg:// address from `#?tgaddr=` and keeps its start payload through
// its own sign-in (telegram-tt: Main.tsx, util/deeplink.ts); the whole address must be
// encoded, since a bare & or ? would split it.
const telegramWeb = computed(() => {
  const address = `tg://resolve?domain=${botName.value}&start=${link.value.searchParams.get('start') ?? ''}`
  return `${TELEGRAM_WEB}#?tgaddr=${encodeURIComponent(address)}`
})

watch(
  () => props.url,
  () => (copied.value = null),
)

// A browser may refuse the clipboard (no permission, page not focused): the text stays on
// the page, so it can be copied by hand.
async function copy(text: string, which: Copied): Promise<void> {
  try {
    await navigator.clipboard.writeText(text)
    copied.value = which
  } catch {
    copied.value = null
  }
}
</script>

<template>
  <div class="flex items-start gap-3" data-test="connect-elsewhere">
    <QrCode v-if="!isPhone" class="shrink-0" :text="url" :label="$t('email.connect.elsewhere.qrLabel')" />
    <div class="flex min-w-0 flex-col gap-2 text-[13px] leading-[1.45] text-muted">
      <span>{{ $t(isPhone ? 'email.connect.elsewhere.notHerePhone' : 'email.connect.elsewhere.notHere') }}</span>
      <button type="button" class="btn btn-sm btn-quiet w-fit" data-test="copy-link" @click="copy(url, 'link')">
        <Check v-if="copied === 'link'" class="size-4" aria-hidden="true" />
        <Copy v-else class="size-4" aria-hidden="true" />
        <span :role="copied === 'link' ? 'status' : undefined">{{
          $t(copied === 'link' ? 'email.connect.elsewhere.copied' : 'email.connect.elsewhere.copyLink')
        }}</span>
      </button>
      <a
        :href="telegramWeb"
        target="_blank"
        rel="noopener noreferrer"
        class="w-fit text-[13px] font-semibold text-brand-ink"
        data-test="telegram-web"
        >{{ $t('email.connect.elsewhere.openWeb') }}</a
      >
      <span>{{ $t('email.connect.elsewhere.byHand', { bot }) }}</span>
      <span class="flex items-center gap-2">
        <code
          class="rounded-md bg-sunk px-1.5 py-0.5 font-mono text-[12px] break-all text-ink"
          data-test="start-message"
          >{{ startMessage }}</code
        >
        <button
          type="button"
          class="btn btn-sm btn-quiet shrink-0"
          data-test="copy-message"
          :aria-label="$t('email.connect.elsewhere.copyMessage')"
          @click="copy(startMessage, 'message')"
        >
          <Check v-if="copied === 'message'" class="size-4" aria-hidden="true" />
          <Copy v-else class="size-4" aria-hidden="true" />
        </button>
      </span>
    </div>
  </div>
</template>
