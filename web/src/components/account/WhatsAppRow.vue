<script setup lang="ts">
// WhatsApp on Account (D71, W3): connect it with a one-use code, see that it's connected, or
// disconnect it. Hidden while Yosan has no WhatsApp number. "Connect" shows the wa.me link
// that opens Yosan's chat with the code typed in, and the code itself for typing by hand;
// the row then asks every few seconds until the chat's "YA" lands or the code runs out. On a
// computer it also shows the link as a QR code, since WhatsApp lives on the phone.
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
import ConfirmBox from '@/components/ConfirmBox.vue'
import QrCode from '@/components/QrCode.vue'
import SettingRow from './SettingRow.vue'

const state = ref<WhatsAppState | null>(null)
const code = ref<ConnectCode | null>(null)
const problem = ref('')
const isAsking = ref(false) // the disconnect question is open
const isPhone = ref(false) // read when a code is made: a phone opens the link, not a QR code
const isConnected = computed(() => Boolean(state.value?.connected_at))
let timer: ReturnType<typeof setInterval> | undefined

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
  if (isConnected.value) {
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
  <SettingRow
    v-if="state?.is_on"
    :label="$t('whatsapp.title')"
    :note="isConnected ? $t('whatsapp.connectedNote') : $t('whatsapp.note')"
    phone-note
    data-test="whatsapp-row"
  >
    <button
      v-if="isConnected"
      type="button"
      class="btn btn-sm btn-quiet shrink-0"
      data-test="whatsapp-disconnect"
      @click="isAsking = true"
    >
      {{ $t('whatsapp.disconnect') }}
    </button>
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
      <div v-if="code" class="flex flex-col gap-2 rounded-xl border border-line bg-sunk p-3" data-test="whatsapp-code">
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
