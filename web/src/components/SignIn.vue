<script setup lang="ts">
// Sign in with Telegram (D21). Telegram's own script opens its login popup and
// hands back data it signed; the server checks that signature and its age.
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { login, loginWithLink } from '@/lib/api'
import { signinTokenFrom } from '@/lib/signin'
import type { TelegramLoginUser } from '@/lib/telegram'

const TELEGRAM_SCRIPT = 'https://telegram.org/js/telegram-widget.js?22'

const props = defineProps<{ botId: string | null }>()
const emit = defineEmits<{ 'signed-in': [] }>()
const problem = ref('')
const isReady = ref(Boolean(window.Telegram))
const route = useRoute()
const router = useRouter()
// A link from the bot (D30) is spent only on a tap: a link preview opening the page spends nothing.
const linkToken = ref<string | null>(null)

// Read through the router once its first navigation is done; clearing the address
// before that would be undone when it finishes.
async function takeLinkFromAddress(): Promise<void> {
  await router.isReady()
  linkToken.value = signinTokenFrom(route.hash)
  if (linkToken.value) await router.replace({ hash: '' }) // off the address bar and the history
}

onMounted(() => {
  void takeLinkFromAddress()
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

async function signInWithLink(): Promise<void> {
  if (!linkToken.value) return
  try {
    await loginWithLink(linkToken.value)
    emit('signed-in')
  } catch {
    problem.value = 'This sign-in link is used or expired. Send /web to the bot for a new one.'
  } finally {
    linkToken.value = null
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
    <button v-if="linkToken" class="btn w-full bg-plum text-white" @click="signInWithLink">Sign in to Ava</button>
    <button class="btn btn-primary w-full" :disabled="!isReady || !botId" @click="signIn">Sign in with Telegram</button>
    <p v-if="!botId" class="text-sm text-muted">Sign-in isn't set up on this server yet.</p>
    <p class="text-sm text-muted">Or send <code>/web</code> to Ava's bot for a sign-in link.</p>
    <p v-if="problem" class="text-plum">{{ problem }}</p>
  </section>
</template>
