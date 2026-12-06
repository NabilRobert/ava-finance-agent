<script setup lang="ts">
// Sign in with Telegram (D21): Telegram's own script opens its login popup and hands
// back data it signed; the server checks that signature and its age. A link from the
// bot's /web (D30) signs in with one more tap instead.
import { ArrowRight, Clock, Send } from 'lucide-vue-next'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { login, loginWithLink, previewLink, type LinkPreview } from '@/lib/api'
import { handle } from '@/lib/person'
import { signinTokenFrom } from '@/lib/signin'
import type { TelegramLoginUser } from '@/lib/telegram'
import BusyLabel from './BusyLabel.vue'
import PersonAvatar from './PersonAvatar.vue'
import StepList from './StepList.vue'
import GateNote from './signin/GateNote.vue'
import WelcomeLayout from './signin/WelcomeLayout.vue'

const TELEGRAM_SCRIPT = 'https://telegram.org/js/telegram-widget.js?22'

const props = defineProps<{ botId: string | null; botUsername: string | null }>()
const emit = defineEmits<{ 'signed-in': [] }>()
const { t } = useI18n()
const problem = ref('')
const isReady = ref(Boolean(window.Telegram))
const route = useRoute()
const router = useRouter()
// A link from the bot is spent only on a tap: a link preview opening the page spends nothing.
const linkToken = ref<string | null>(null)
const whose = ref<LinkPreview | null>(null) // "Masuk sebagai …", read without spending the link
const isSigningIn = ref(false)
const bot = computed(() => (props.botUsername ? `@${props.botUsername}` : 'bot Yosan'))
const botSteps = computed(() => [
  { title: t('signin.steps.open', { bot: bot.value }) },
  { title: t('signin.steps.web') },
  { title: t('signin.steps.tap') },
])

// Read through the router once its first navigation is done; clearing the address
// before that would be undone when it finishes.
async function takeLinkFromAddress(): Promise<void> {
  await router.isReady()
  linkToken.value = signinTokenFrom(route.hash)
  if (!linkToken.value) return
  await router.replace({ hash: '' }) // off the address bar and the history
  await showWhose(linkToken.value)
}

// A used or expired link says so at once, rather than after a tap.
async function showWhose(token: string): Promise<void> {
  try {
    whose.value = await previewLink(token)
  } catch {
    problem.value = t('signin.linkUsed')
    linkToken.value = null
  }
}

function loadTelegramScript(): void {
  if (window.Telegram) return
  const script = document.createElement('script')
  script.src = TELEGRAM_SCRIPT
  script.async = true
  script.onload = () => (isReady.value = true)
  script.onerror = () => (problem.value = t('signin.widgetFailed'))
  document.head.appendChild(script)
}

onMounted(() => {
  void takeLinkFromAddress()
  loadTelegramScript()
})
// A link opened while this page is already showing changes only the address's # part.
watch(
  () => route.hash,
  (hash) => {
    if (signinTokenFrom(hash)) void takeLinkFromAddress()
  },
)

async function signedBy(user: TelegramLoginUser | false): Promise<void> {
  if (!user) return // the person closed the popup
  try {
    await login(user)
    emit('signed-in')
  } catch {
    problem.value = t('signin.refused')
  }
}

// On success the button keeps saying "Masuk…" until the app swaps this page out.
async function signInWithLink(): Promise<void> {
  if (!linkToken.value) return
  isSigningIn.value = true
  try {
    await loginWithLink(linkToken.value)
    emit('signed-in')
  } catch {
    problem.value = t('signin.linkUsed')
    linkToken.value = null
    isSigningIn.value = false
  }
}

function signIn(): void {
  if (!props.botId || !window.Telegram) return
  window.Telegram.Login.auth({ bot_id: props.botId, request_access: 'write' }, signedBy)
}
</script>

<template>
  <WelcomeLayout v-if="linkToken" :kicker="$t('signin.linkKicker')" :head="$t('signin.linkHead')">
    <div class="flex flex-col gap-[18px]">
      <div
        v-if="whose?.display_name"
        class="flex items-center gap-3.5 rounded-xs border border-line bg-card p-4"
        data-test="link-person"
      >
        <PersonAvatar :name="whose.display_name" />
        <span class="flex min-w-0 flex-col">
          <span class="text-sm text-muted">{{ $t('signin.signingInAs') }}</span>
          <span class="truncate text-xl font-semibold">{{ whose.display_name }}</span>
          <span v-if="whose.username" class="text-sm text-muted">{{ handle(whose.username) }}</span>
        </span>
      </div>
      <button class="btn btn-primary h-[54px] text-[17px]" :disabled="isSigningIn" @click="signInWithLink">
        <BusyLabel :busy="isSigningIn" :label="$t('signin.linkButton')" :busy-label="$t('loading.signingIn')" />
        <ArrowRight v-if="!isSigningIn" class="size-5" aria-hidden="true" />
      </button>
      <span class="flex items-center gap-2 text-[15px] text-muted"
        ><Clock class="size-4" aria-hidden="true" />{{ $t('signin.linkNote') }}</span
      >
      <button class="w-fit text-left text-[15px] text-plum-ink" @click="linkToken = null">
        {{ $t('signin.notYou') }}
      </button>
      <span class="text-sm leading-normal text-pretty text-muted">{{ $t('signin.notInvited') }}</span>
      <GateNote v-if="problem" kind="link" :text="problem" />
    </div>
  </WelcomeLayout>
  <WelcomeLayout v-else :kicker="$t('signin.kicker')" :head="$t('signin.head')">
    <div class="flex flex-col gap-[22px]">
      <button class="btn btn-primary h-[54px] text-[17px]" :disabled="!isReady || !botId" @click="signIn">
        <Send class="size-5" aria-hidden="true" />{{ $t('signin.telegram') }}
      </button>
      <p v-if="!botId" class="m-0 text-sm text-muted">{{ $t('signin.notSetUp') }}</p>
      <div class="flex items-center gap-3 text-sm text-muted">
        <span class="h-px flex-1 bg-line" />{{ $t('signin.orBot') }}<span class="h-px flex-1 bg-line" />
      </div>
      <StepList :steps="botSteps" small />
      <a
        v-if="botUsername"
        :href="`https://t.me/${botUsername}`"
        class="btn btn-quiet h-12 no-underline"
        target="_blank"
        rel="noopener"
      >
        {{ $t('signin.openBot', { bot }) }}
      </a>
      <span class="text-sm leading-normal text-pretty text-muted">{{ $t('signin.notInvited') }}</span>
      <GateNote v-if="problem" kind="link" :text="problem" />
    </div>
  </WelcomeLayout>
</template>
