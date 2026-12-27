<script setup lang="ts">
// The /web link's page (D77, boards LinkCode, LinkCodeWrong, LinkGone): the link from the
// chat, Telegram or WhatsApp (D118), only opens this page, and the person signs in by typing
// the code the chat sends with it. Opening the page spends nothing (a link preview opens it
// too); a wrong code costs one try, and a link that is used, expired or out of tries shows
// LinkGone with the way to a new one. The code's length, the link's minutes and the tries come from the
// server's preview, never from this page.
// Opened while signed in, the page first says whose session it would replace and whose it
// opens, and keeping the current sign-in is the main button (bug 120): a link and code
// passed on by someone else must not swap accounts under a page that looks like your own.
// The code then waits for the switch button instead of signing in as the last box fills,
// and Enter in the boxes does nothing (evidence 105): only a press of the switch button
// switches, so that button is not the form's submit button while signed in.
import { ArrowRight, Clock, Mail, MessageCircle, Send } from 'lucide-vue-next'
import { computed, nextTick, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError, loginWithLink, previewLink, type LinkPreview } from '@/lib/api'
import { handle, nameWithHandle } from '@/lib/person'
import { useWhatsAppLinks } from '@/lib/whatsapp'
import BusyLabel from '../ui/BusyLabel.vue'
import CodeInput from '../ui/CodeInput.vue'
import FieldProblem from '../ui/FieldProblem.vue'
import NoteBox from '../ui/NoteBox.vue'
import PersonAvatar from '../ui/PersonAvatar.vue'
import GateNote from './GateNote.vue'
import WelcomeLayout from './WelcomeLayout.vue'

const WRONG_CODE = 401

// `isSignedIn`: opened while signed in (bug 118), so leaving keeps that session.
// `currentName`, `currentUsername`: that session's Telegram name and @username; null when
// it has none (an email sign-up), or when not signed in.
const props = defineProps<{
  token: string
  botUsername: string | null
  isSignedIn?: boolean
  currentName?: string | null
  currentUsername?: string | null
}>()
const emit = defineEmits<{ 'signed-in': []; leave: [] }>()
const { t } = useI18n()
const whose = ref<LinkPreview | null>(null)
const isGone = ref(false)
const code = ref('')
const triesLeft = ref<number | null>(null) // set only after a wrong code, for its warning
const isSigningIn = ref(false)
const codeBoxes = ref<InstanceType<typeof CodeInput> | null>(null)
const { signIn: whatsappSignIn } = useWhatsAppLinks() // a dead link doesn't say which chat it came from
const bot = computed(() => handle(props.botUsername) ?? t('signin.botFallback'))
const switchWarning = computed(() => {
  const other = nameWithHandle(whose.value?.display_name, whose.value?.username) ?? t('signin.anotherAccount')
  const current = nameWithHandle(props.currentName, props.currentUsername)
  if (current === null) return t('signin.switchWarningUnnamed', { other })
  return t('signin.switchWarning', { current, other })
})
const isComplete = computed(() => whose.value !== null && code.value.length === whose.value.code_digits)

onMounted(async () => {
  try {
    whose.value = await previewLink(props.token)
  } catch {
    isGone.value = true
  }
})

function triesFrom(error: unknown): number | null {
  if (!(error instanceof ApiError) || error.status !== WRONG_CODE) return null
  const tries = error.body.tries_left
  return typeof tries === 'number' ? tries : null
}

// On success the button keeps saying "Masuk…" until the app swaps this page out.
function signInOnLastBox(): void {
  if (!props.isSignedIn) void signIn()
}

// Enter in a code box submits the form: signed out, that signs in; signed in, it would
// switch accounts without the switch button, so it does nothing.
function signInOnEnter(): void {
  if (!props.isSignedIn) void signIn()
}

function switchAccounts(): void {
  if (props.isSignedIn) void signIn()
}

async function signIn(): Promise<void> {
  if (!isComplete.value || isSigningIn.value) return
  isSigningIn.value = true
  try {
    await loginWithLink(props.token, code.value)
    emit('signed-in')
  } catch (error) {
    isSigningIn.value = false
    triesLeft.value = triesFrom(error)
    if (triesLeft.value === null) isGone.value = true
    code.value = ''
    await nextTick() // the boxes come back on before they can take focus
    codeBoxes.value?.focus()
  }
}
</script>

<template>
  <WelcomeLayout v-if="isGone" compact :kicker="$t('signin.linkKicker')" :head="$t('signin.linkGoneHead')">
    <div class="flex flex-col gap-3.5" data-test="link-gone">
      <GateNote kind="gone" :text="$t('signin.linkUsed')" />
      <p class="m-0 text-[15px] leading-normal text-pretty">{{ $t('signin.linkAgain') }}</p>
      <a
        v-if="botUsername"
        :href="`https://t.me/${botUsername}`"
        class="btn btn-primary no-underline"
        target="_blank"
        rel="noopener"
      >
        <Send class="size-5" aria-hidden="true" />{{ $t('signin.openBot', { bot }) }}
      </a>
      <a
        v-if="whatsappSignIn"
        :href="whatsappSignIn"
        class="btn btn-quiet no-underline"
        target="_blank"
        rel="noopener noreferrer"
        data-test="link-again-whatsapp"
      >
        <MessageCircle class="size-5" aria-hidden="true" />{{ $t('whatsapp.chat.getLink') }}
      </a>
      <button type="button" class="flex w-fit items-center gap-2 text-[15px] text-plum-ink" @click="emit('leave')">
        <Mail class="size-4" aria-hidden="true" />{{ $t(isSignedIn ? 'signin.keepSession' : 'signin.otherWay') }}
      </button>
    </div>
  </WelcomeLayout>
  <WelcomeLayout v-else hides-about-link compact :kicker="$t('signin.linkKicker')" :head="$t('signin.linkHead')">
    <form v-if="whose" class="flex flex-col gap-3.5" @submit.prevent="signInOnEnter">
      <template v-if="isSignedIn">
        <NoteBox kind="alert" warn :text="switchWarning" data-test="switch-warning" />
        <button type="button" class="btn btn-primary" data-test="keep-session" @click="emit('leave')">
          {{ $t('signin.keepSession') }}
        </button>
      </template>
      <div v-if="whose.display_name" class="card flex items-center gap-3.5 rounded-[18px] p-4" data-test="link-person">
        <PersonAvatar :name="whose.display_name" />
        <span class="flex min-w-0 flex-col">
          <span class="text-sm text-muted">{{ $t('signin.signingInAs') }}</span>
          <span class="truncate text-xl font-semibold">{{ whose.display_name }}</span>
          <span v-if="whose.username" class="text-sm text-muted">{{ handle(whose.username) }}</span>
        </span>
      </div>
      <div class="flex flex-col gap-2.5">
        <span class="text-[15px] font-bold">{{ $t('signin.codeLabel') }}</span>
        <CodeInput
          ref="codeBoxes"
          v-model="code"
          :length="whose.code_digits"
          :label="$t('signin.codeGroup', { length: whose.code_digits })"
          :error="triesLeft !== null && code === ''"
          :disabled="isSigningIn"
          @complete="signInOnLastBox"
        />
        <FieldProblem v-if="triesLeft !== null" :text="$t('signin.codeWrong', { tries: triesLeft })" />
      </div>
      <button
        :type="isSignedIn ? 'button' : 'submit'"
        class="btn"
        :class="isSignedIn ? 'btn-quiet' : 'btn-primary'"
        :disabled="!isComplete || isSigningIn"
        data-test="link-submit"
        @click="switchAccounts"
      >
        <BusyLabel
          :busy="isSigningIn"
          :label="$t(isSignedIn ? 'signin.switchButton' : 'signin.linkButton')"
          :busy-label="$t('loading.signingIn')"
        />
        <ArrowRight v-if="!isSigningIn" class="size-5" aria-hidden="true" />
      </button>
      <span class="flex items-start gap-2 text-[13px] leading-[1.45] text-muted">
        <Clock class="mt-px size-[15px] shrink-0" aria-hidden="true" />{{
          $t('signin.linkNote', { minutes: whose.minutes })
        }}
      </span>
      <NoteBox kind="monitor" :text="$t('signin.browserHint')" />
      <button v-if="!isSignedIn" type="button" class="w-fit text-left text-[15px] text-muted" @click="emit('leave')">
        {{ $t('signin.notYou') }}
      </button>
    </form>
  </WelcomeLayout>
</template>
