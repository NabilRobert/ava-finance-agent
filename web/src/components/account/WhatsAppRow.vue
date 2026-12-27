<script setup lang="ts">
// WhatsApp on Account (D71, W3): connect it with a one-use code, see that it's connected, or
// disconnect it. Hidden while Yosan has no WhatsApp number. "Connect" shows the wa.me link
// that opens Yosan's chat with the code typed in, and the code itself for typing by hand;
// the row then asks every few seconds until the chat's "YA" lands or the code runs out. On a
// computer it also shows the link as a QR code, since WhatsApp lives on the phone. Once
// connected, "Open chat" beside Disconnect opens Yosan's chat (nothing typed), so nobody has to
// save the number; it only opens a chat the person starts (W1).
// Someone with no Telegram and no email has only WhatsApp to get in with, so Yosan refuses to
// disconnect it (D118): the row says why and offers "Change number" instead, the same code sent
// from the new number, which takes the old one's place when it says YA.
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { failureMessage } from '@/lib/failure'
import { isPhoneScreen } from '@/lib/screen'
import {
  CONNECTED_CHECK_MS,
  disconnectWhatsApp,
  isExpired,
  newConnectCode,
  readWhatsApp,
  type ConnectCode,
  type WhatsAppState,
} from '@/lib/whatsapp'
import ConfirmBox from '@/components/ui/ConfirmBox.vue'
import WhatsAppCodeCard from '@/components/signin/WhatsAppCodeCard.vue'
import SettingRow from './SettingRow.vue'

const state = ref<WhatsAppState | null>(null)
const code = ref<ConnectCode | null>(null)
const problem = ref('')
const isAsking = ref(false) // the disconnect question is open
const isPhone = ref(false) // read when a code is made: a phone opens the link, not a QR code
const isConnected = computed(() => Boolean(state.value?.connected_at))
const isOnlyWayIn = computed(() => isConnected.value && state.value?.is_only_way_in === true)
const note = computed(() => {
  if (isOnlyWayIn.value) return 'whatsapp.onlyWayIn'
  return isConnected.value ? 'whatsapp.connectedNote' : 'whatsapp.note'
})
const chatLink = computed(() => state.value?.chat_link ?? null) // null while WhatsApp is off
let timer: ReturnType<typeof setInterval> | undefined
let connectedBefore: string | null = null // as the code was made: a change of number is a new time

function stopChecking(): void {
  clearInterval(timer)
  timer = undefined
}

async function checkConnected(): Promise<void> {
  if (code.value && isExpired(code.value)) {
    code.value = null
    stopChecking()
    return
  }
  state.value = await readWhatsApp()
  if (isConnected.value && state.value.connected_at !== connectedBefore) {
    code.value = null
    stopChecking()
  }
}

async function attempt(action: () => Promise<void>): Promise<void> {
  problem.value = ''
  try {
    await action()
  } catch (error) {
    problem.value = failureMessage(error)
  }
}

const connect = () =>
  attempt(async () => {
    isPhone.value = isPhoneScreen()
    connectedBefore = state.value?.connected_at ?? null
    code.value = await newConnectCode()
    stopChecking()
    timer = setInterval(() => void attempt(checkConnected), CONNECTED_CHECK_MS)
  })

const disconnect = () =>
  attempt(async () => {
    await disconnectWhatsApp()
    isAsking.value = false
    state.value = await readWhatsApp()
  })

onMounted(() =>
  attempt(async () => {
    state.value = await readWhatsApp()
  }),
)
onUnmounted(stopChecking)
</script>

<template>
  <SettingRow v-if="state?.is_on" :label="$t('whatsapp.title')" :note="$t(note)" phone-note data-test="whatsapp-row">
    <span v-if="isConnected" class="flex min-w-0 flex-wrap justify-end gap-2">
      <a
        v-if="chatLink"
        :href="chatLink"
        target="_blank"
        rel="noopener noreferrer"
        class="btn btn-sm btn-primary no-underline"
        data-test="whatsapp-open-chat"
        >{{ $t('whatsapp.openChat') }}</a
      >
      <button
        v-if="isOnlyWayIn && !code"
        type="button"
        class="btn btn-sm btn-quiet"
        data-test="whatsapp-change-number"
        @click="connect"
      >
        {{ $t('whatsapp.changeNumber') }}
      </button>
      <button
        v-if="!isOnlyWayIn"
        type="button"
        class="btn btn-sm btn-quiet"
        data-test="whatsapp-disconnect"
        @click="isAsking = true"
      >
        {{ $t('whatsapp.disconnect') }}
      </button>
    </span>
    <button
      v-else-if="!code"
      type="button"
      class="btn btn-sm btn-primary shrink-0"
      data-test="whatsapp-connect"
      @click="connect"
    >
      {{ $t('whatsapp.connect') }}
    </button>
    <template #below>
      <span v-if="isConnected" class="text-sm font-semibold text-pos" data-test="whatsapp-connected">{{
        $t('whatsapp.connected')
      }}</span>
      <WhatsAppCodeCard v-if="code" :code="code" :is-phone="isPhone" />
      <ConfirmBox
        v-if="isAsking"
        :message="$t('whatsapp.disconnectQuestion')"
        :confirm-label="$t('whatsapp.disconnect')"
        @confirm="disconnect"
        @cancel="isAsking = false"
      />
      <span v-if="problem" class="text-sm text-neg" role="alert">{{ problem }}</span>
    </template>
  </SettingRow>
</template>
