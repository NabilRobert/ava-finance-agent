<script setup lang="ts">
// The /web link's page (D77, boards LinkCode, LinkCodeWrong, LinkGone): the link from the
// bot only opens this page, and the person signs in by typing the code the chat shows under
// the link. Opening the page spends nothing (a link preview opens it too); a wrong code
// costs one try, and a link that is used, expired or out of tries shows LinkGone with the
// way to a new one. The code's length, the link's minutes and the tries come from the
// server's preview, never from this page.
import { ArrowRight, Clock, Mail, Send } from 'lucide-vue-next'
import { computed, nextTick, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError, loginWithLink, previewLink, type LinkPreview } from '@/lib/api'
import { handle } from '@/lib/person'
import BusyLabel from '../ui/BusyLabel.vue'
import CodeInput from '../ui/CodeInput.vue'
import FieldProblem from '../ui/FieldProblem.vue'
import NoteBox from '../ui/NoteBox.vue'
import PersonAvatar from '../ui/PersonAvatar.vue'
import GateNote from './GateNote.vue'
import WelcomeLayout from './WelcomeLayout.vue'

const WRONG_CODE = 401

// `isSignedIn`: opened while signed in (bug 118), so leaving keeps that session.
const props = defineProps<{ token: string; botUsername: string | null; isSignedIn?: boolean }>()
const emit = defineEmits<{ 'signed-in': []; leave: [] }>()
const { t } = useI18n()
const whose = ref<LinkPreview | null>(null)
const isGone = ref(false)
const code = ref('')
const triesLeft = ref<number | null>(null) // set only after a wrong code, for its warning
const isSigningIn = ref(false)
const codeBoxes = ref<InstanceType<typeof CodeInput> | null>(null)
const bot = computed(() => handle(props.botUsername) ?? t('signin.botFallback'))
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
      <p class="m-0 text-[15px] leading-normal text-pretty">{{ $t('signin.linkAgain', { bot }) }}</p>
      <a
        v-if="botUsername"
        :href="`https://t.me/${botUsername}`"
        class="btn btn-primary no-underline"
        target="_blank"
        rel="noopener"
      >
        <Send class="size-5" aria-hidden="true" />{{ $t('signin.openBot', { bot }) }}
      </a>
      <button type="button" class="flex w-fit items-center gap-2 text-[15px] text-plum-ink" @click="emit('leave')">
        <Mail class="size-4" aria-hidden="true" />{{ $t(isSignedIn ? 'signin.keepSession' : 'signin.otherWay') }}
      </button>
    </div>
  </WelcomeLayout>
  <WelcomeLayout v-else hides-about-link compact :kicker="$t('signin.linkKicker')" :head="$t('signin.linkHead')">
    <form v-if="whose" class="flex flex-col gap-3.5" @submit.prevent="signIn">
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
          @complete="signIn"
        />
        <FieldProblem v-if="triesLeft !== null" :text="$t('signin.codeWrong', { tries: triesLeft })" />
      </div>
      <button type="submit" class="btn btn-primary" :disabled="!isComplete || isSigningIn">
        <BusyLabel :busy="isSigningIn" :label="$t('signin.linkButton')" :busy-label="$t('loading.signingIn')" />
        <ArrowRight v-if="!isSigningIn" class="size-5" aria-hidden="true" />
      </button>
      <span class="flex items-start gap-2 text-[13px] leading-[1.45] text-muted">
        <Clock class="mt-px size-[15px] shrink-0" aria-hidden="true" />{{
          $t('signin.linkNote', { minutes: whose.minutes })
        }}
      </span>
      <NoteBox kind="monitor" :text="$t('signin.browserHint')" />
      <button type="button" class="w-fit text-left text-[15px] text-muted" @click="emit('leave')">
        {{ $t(isSignedIn ? 'signin.keepSession' : 'signin.notYou') }}
      </button>
    </form>
  </WelcomeLayout>
</template>
