<script setup lang="ts">
// Sign in with Telegram (D21). Telegram's own script opens its login popup and
// hands back data it signed; the server checks that signature and its age.
import { onMounted, ref } from 'vue'
import { login } from '@/lib/api'
import type { TelegramLoginUser } from '@/lib/telegram'

const TELEGRAM_SCRIPT = 'https://telegram.org/js/telegram-widget.js?22'

const props = defineProps<{ botId: string | null }>()
const emit = defineEmits<{ 'signed-in': [] }>()
const problem = ref('')
const isReady = ref(Boolean(window.Telegram))

onMounted(() => {
  if (window.Telegram) return
  const script = document.createElement('script')
  script.src = TELEGRAM_SCRIPT
  script.async = true
  script.onload = () => (isReady.value = true)
  script.onerror = () => (problem.value = "Telegram's sign-in didn't load. Check your connection and reload.")
  document.head.appendChild(script)
})

async function signedBy(user: TelegramLoginUser | false): Promise<void> {
  if (!user) return // the person closed the popup
  try {
    await login(user)
    emit('signed-in')
  } catch {
    problem.value = 'Telegram sign-in was refused. Please try again.'
  }
}

function signIn(): void {
  if (!props.botId || !window.Telegram) return
  window.Telegram.Login.auth({ bot_id: props.botId, request_access: 'write' }, signedBy)
}
</script>

<template>
  <section class="space-y-3">
    <p>Ava keeps track of your money from a chat. Sign in with your Telegram account.</p>
    <button
      class="rounded bg-sky-600 px-4 py-2 text-white disabled:opacity-50"
      :disabled="!isReady || !botId"
      @click="signIn"
    >
      Sign in with Telegram
    </button>
    <p v-if="!botId" class="text-sm text-stone-500">Sign-in isn't set up on this server yet.</p>
    <p v-if="problem" class="text-red-700">{{ problem }}</p>
  </section>
</template>
