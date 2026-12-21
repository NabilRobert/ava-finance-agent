<script setup lang="ts">
// WhatsApp as a web sign-up's first chat (D87), offered under Connect Telegram while Yosan
// has a WhatsApp number; the page shows it only with WEB_SIGNUP_ON (D94), and Yosan refuses
// a waiting sign-up's code on its own while the switch is off. "Connect WhatsApp" makes a one-use code; the chat's "YA" lets the
// account in, which the page notices as it does for Telegram, by asking /api/me, so this
// only says when to start asking. A code that runs out goes back to the button. The code's
// minutes come from the server.
import { MessageCircle } from 'lucide-vue-next'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { failureMessage } from '@/lib/failure'
import { isPhoneScreen } from '@/lib/screen'
import { newConnectCode, readWhatsApp, type ConnectCode } from '@/lib/whatsapp'
import WhatsAppCodeCard from '../WhatsAppCodeCard.vue'

const MS_PER_MINUTE = 60_000

const emit = defineEmits<{ started: [] }>()
const isOn = ref(false)
const code = ref<ConnectCode | null>(null)
const isPhone = ref(false) // read when a code is made: a phone opens the link, not a QR code
const problem = ref('')
let expiry: ReturnType<typeof setTimeout> | undefined

async function connect(): Promise<void> {
  problem.value = ''
  clearTimeout(expiry)
  try {
    isPhone.value = isPhoneScreen()
    code.value = await newConnectCode()
  } catch (error) {
    problem.value = failureMessage(error)
    return
  }
  expiry = setTimeout(() => (code.value = null), code.value.minutes * MS_PER_MINUTE)
  emit('started')
}

// Telegram stays on offer if this can't be read, so a failure here is simply no WhatsApp.
onMounted(async () => {
  try {
    isOn.value = (await readWhatsApp()).is_on
  } catch {
    isOn.value = false
  }
})
onBeforeUnmount(() => clearTimeout(expiry))
</script>

<template>
  <div
    v-if="isOn"
    class="flex flex-col gap-3 border-t border-line pt-3.5 short:gap-2.5 short:pt-2.5"
    data-test="connect-whatsapp"
  >
    <p class="m-0 text-[15px] leading-normal text-pretty">{{ $t('whatsapp.firstChat.body') }}</p>
    <WhatsAppCodeCard v-if="code" :code="code" :is-phone="isPhone" />
    <button v-else type="button" class="btn btn-quiet" data-test="whatsapp-connect" @click="connect">
      <MessageCircle class="size-5" aria-hidden="true" />{{ $t('whatsapp.firstChat.connect') }}
    </button>
    <span v-if="problem" class="text-sm text-neg" role="alert">{{ problem }}</span>
  </div>
</template>
