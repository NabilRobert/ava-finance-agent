<script setup lang="ts">
// The sign-in form, in one of its two ways (boards SignIn, DesktopSignIn, SignInPassword).
// Sign in: the email form leads (D74, with the password way), then the quiet ways: "Chat on
// WhatsApp" while Yosan has a number, then Telegram, with the chat's /web steps folded behind
// "Already chat with Yosan?" right under it, so the page fits the screen with no scroll. With
// email off, Telegram is the only way in and the steps stay open.
// WhatsApp comes before Telegram because most people new to Yosan come from WhatsApp; with no
// number the screen is as it was. Only Sign in as the first screen offers it: with the choice
// on, the choice (SignInChoice) does. Offered, it makes room (WelcomeLayout's `needsRoom`), a
// mid screen drops the "or" line, and its note is one line, with "Get a link on WhatsApp" in
// the fold for someone who has an account: the screen scrolled by up to 153px on phones
// otherwise (bug 162).
// Create an account (`isSignUp`, D94): the email form asks only for a code (there's no
// password yet), and Telegram's login, which takes a new person to the agreement already.
// It has no /web steps, which are for an account the bot already knows. It has no WhatsApp
// either: at 375x667 in ja, with Telegram's error showing, it would no longer fit.
// With the choice on (`hasChoice`), a quiet row at the foot of the card switches to the other
// way or goes back to the choice; one row, not two, to keep the fit. SignIn owns what outlives
// a way: the Telegram script, the code step and the way itself.
import { ArrowLeft, ChevronDown, MessageCircle, Send } from 'lucide-vue-next'
import { computed, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import { handle } from '@/lib/person'
import type { CodeSent } from '@/lib/emailSignin'
import StepList from '../ui/StepList.vue'
import ChatOnWhatsApp from './ChatOnWhatsApp.vue'
import EmailStart from './EmailStart.vue'
import GateNote from './GateNote.vue'
import WelcomeLayout from './WelcomeLayout.vue'

const props = defineProps<{
  botId: string | null
  botUsername: string | null
  emailSiteKey?: string | null // Turnstile's key, only while email sign-in is on (D82)
  isSignUp: boolean // the Create way, not Sign in
  hasChoice: boolean // a choice came first, so this way offers the other one and Back
  isTelegramReady: boolean // Telegram's script has loaded
  startEmail: string // the address back from the code page, to fix a typo
  problem: string // why Telegram's sign-in failed, or '' while it hasn't
  whatsappGreeting: string | null // the "Chat on WhatsApp" link; null: Yosan has no number
  whatsappSignIn: string | null // the same chat, asking for a sign-in link (D118)
}>()
const emit = defineEmits<{
  'code-sent': [email: string, sent: CodeSent, isReset: boolean]
  'signed-in': []
  telegram: []
  switch: [way: 'sign-in' | 'sign-up']
  back: []
}>()
const { t } = useI18n()
const isWhatsAppOffered = computed(() => Boolean(props.whatsappGreeting) && !props.hasChoice && !props.isSignUp)
const isBotHelpOpen = ref(false) // "Already chat with Yosan?" unfolded, with email on
const isBotHelpShown = computed(() => !props.emailSiteKey || isBotHelpOpen.value)
// Shown and hidden, never removed, so the toggle's aria-controls always names it.
const botHelpId = useId()
const bot = computed(() => handle(props.botUsername) ?? t('signin.botFallback'))
const botSteps = computed(() => [
  { title: t('signin.steps.open', { bot: bot.value }) },
  { title: t('signin.steps.web') },
  { title: t('signin.steps.tap') },
])

const words = computed(() =>
  props.isSignUp
    ? { kicker: 'email.way.createKicker', head: 'email.way.createHead', telegram: 'email.way.createTelegram' }
    : {
        kicker: 'signin.kicker',
        head: 'signin.head',
        telegram: props.emailSiteKey ? 'email.start.telegram' : 'signin.telegram',
      },
)
// The other way, named from this one's side: "New to Yosan?" or "Already have an account?".
const otherWay = computed(() =>
  props.isSignUp
    ? ({ way: 'sign-in', question: 'email.way.haveAccount', label: 'email.way.signIn', test: 'have-account' } as const)
    : ({ way: 'sign-up', question: 'email.way.newHere', label: 'email.way.create', test: 'to-sign-up' } as const),
)
</script>

<template>
  <!-- After the choice, which showed the headline and the demo, a way is compact like the code
       step: its name moves up, and the room pays for the switch row (measured, 360x640 to 1920x1080). -->
  <WelcomeLayout :kicker="$t(words.kicker)" :head="$t(words.head)" :compact="hasChoice" :needs-room="isWhatsAppOffered">
    <div class="flex flex-col gap-[22px] mid:gap-3.5 short:gap-2.5">
      <template v-if="emailSiteKey">
        <EmailStart
          :site-key="emailSiteKey"
          :start-email="startEmail"
          :is-sign-up="isSignUp"
          @code-sent="(email, sent, isReset) => emit('code-sent', email, sent, isReset)"
          @signed-in="emit('signed-in')"
        />
        <!-- a short screen drops the "or" line, and so does a mid one with WhatsApp offered (bug
             162): the quiet buttons still follow the form -->
        <div
          class="flex items-center gap-3 text-sm text-muted short:hidden"
          :class="{ 'mid:hidden': isWhatsAppOffered }"
          data-test="or-line"
        >
          <span class="h-px flex-1 bg-line" />{{ $t('email.start.or') }}<span class="h-px flex-1 bg-line" />
        </div>
      </template>
      <!-- WhatsApp comes first: most people new to Yosan come from it. Both stay quiet beside
           the email form, so the order does the work; its note sits right under its own button. -->
      <ChatOnWhatsApp
        v-if="isWhatsAppOffered && whatsappGreeting"
        :link="whatsappGreeting"
        :note="$t('whatsapp.chat.noteShort')"
      />
      <button
        class="btn"
        :class="emailSiteKey ? 'btn-quiet' : 'btn-primary'"
        :disabled="!isTelegramReady || !botId"
        data-test="telegram-sign-in"
        @click="emit('telegram')"
      >
        <Send class="size-5" aria-hidden="true" />{{ $t(words.telegram) }}
      </button>
      <p v-if="!botId" class="m-0 text-sm text-muted">{{ $t('signin.notSetUp') }}</p>
      <template v-if="!isSignUp">
        <button
          v-if="emailSiteKey"
          type="button"
          class="flex w-fit items-center gap-1.5 text-[15px] font-bold"
          :aria-expanded="isBotHelpOpen"
          :aria-controls="botHelpId"
          data-test="bot-help"
          @click="isBotHelpOpen = !isBotHelpOpen"
        >
          {{ $t('email.start.alreadyBot') }}
          <ChevronDown
            class="size-4 transition-transform motion-reduce:transition-none"
            :class="{ 'rotate-180': isBotHelpOpen }"
            aria-hidden="true"
          />
        </button>
        <div v-else class="flex items-center gap-3 text-sm text-muted">
          <span class="h-px flex-1 bg-line" />{{ $t('signin.orBot') }}<span class="h-px flex-1 bg-line" />
        </div>
        <div v-show="isBotHelpShown" :id="botHelpId" class="flex flex-col gap-[22px] mid:gap-3.5" data-test="bot-steps">
          <StepList :steps="botSteps" quiet />
          <a
            v-if="botUsername"
            :href="`https://t.me/${botUsername}`"
            class="btn btn-quiet no-underline"
            target="_blank"
            rel="noopener"
          >
            {{ $t('signin.openBot', { bot }) }}
          </a>
          <!-- the chat's own "web", for someone who has an account: "Chat on WhatsApp"'s
               one-line note above speaks to someone new -->
          <a
            v-if="whatsappSignIn"
            :href="whatsappSignIn"
            class="btn btn-quiet no-underline"
            target="_blank"
            rel="noopener noreferrer"
            data-test="sign-in-whatsapp"
          >
            <MessageCircle class="size-5" aria-hidden="true" />{{ $t('whatsapp.chat.getLink') }}
          </a>
          <!-- with the choice on, the row below already asks "New to Yosan?" -->
          <span v-if="!hasChoice" class="text-sm leading-normal text-pretty text-muted">{{
            $t('signin.newHere')
          }}</span>
        </div>
      </template>
      <GateNote v-if="problem" kind="link" :text="problem" data-test="telegram-problem" />
      <div
        v-if="hasChoice"
        class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-[15px]"
        data-test="way-switch"
      >
        <button type="button" class="flex items-center gap-2 text-muted" data-test="way-back" @click="emit('back')">
          <ArrowLeft class="size-4" aria-hidden="true" />{{ $t('email.way.back') }}
        </button>
        <span class="text-muted"
          >{{ $t(otherWay.question) }}
          <button
            type="button"
            class="font-bold text-plum-ink"
            :data-test="otherWay.test"
            @click="emit('switch', otherWay.way)"
          >
            {{ $t(otherWay.label) }}
          </button></span
        >
      </div>
    </div>
  </WelcomeLayout>
</template>
