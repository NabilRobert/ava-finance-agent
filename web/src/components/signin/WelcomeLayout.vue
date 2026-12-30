<script setup lang="ts">
// Everything before Yosan's pages: signing in, loading, waiting for approval, the agreement
// and the first setup (boards SignIn, DesktopSignIn, Agreement, Setup). On a phone a brand
// header opens the page: the wordmark and the language, then the headline over a short demo,
// or with `compact` the step's kicker and title (Agreement, Setup). On a desktop the page
// sits on the pattern: the headline, three chips and the step on a card on the left, the bot
// chatting in a brand panel on the right, once the screen is wide enough for both (`stacked`
// in style.css); a narrower desktop shows the card alone. The `steps` slot holds Setup's step indicator;
// `head-after` sits at the end of a compact title (SetupSuccess's burst).
// The foot (WelcomeFooter) links to the agreement (D35), which anyone may read before signing in.
//
// The page is exactly the screen's height (100dvh, which phones get right, unlike vh), so
// it fits with no page scroll: the card can shrink, and a long part inside it (the
// agreement's text) scrolls in its own box while the buttons stay in view. A short screen
// (the `short` variant in style.css) gets a smaller hero, no demo on a phone, no chips on a
// desktop, and tighter spacing. A `mid` screen (under 960px) gets a shorter demo and tighter
// gaps on a phone (a 375x812 phone scrolled by up to 28px with the roomy ones);
// on a desktop it gets the same smaller headline, no chips and a tighter card as a short one,
// since a 1440x900 MacBook's Chrome window (790px) scrolled by up to 113px with the roomy
// ones (bug 101), and a compact step (agreement, code, Connect) no headline at all: its card
// names the step. On a short desktop any step whose card names it (sign-in too) drops the
// headline, as 1280x690 and 800x600 windows still scrolled with it. Content that still can't
// fit lets the page scroll as before.
// Dropped, the headline stays as a visually hidden h1 (sr-only, which takes no space), so a
// screen reader still finds one h1 on every step (evidence 103).
// Two traps cost those windows 32px more. Tailwind puts the custom height variants after
// `md`, so a phone's `short:` value beats a desktop's plain `md:` one: the desktop needs its
// own `short:md:` (the column's top padding). And an empty steps row still takes a gap, so it
// renders only when a step fills the slot.
import { Lock, Ticket } from 'lucide-vue-next'
import { computed } from 'vue'
import AvaKite from '@/components/brand/AvaKite.vue'
import AvaWordmark from '@/components/brand/AvaWordmark.vue'
import LangSwitch from '@/layout/LangSwitch.vue'
import { handle } from '@/lib/person'
import { session } from '@/lib/session'
import DemoChat from './DemoChat.vue'
import WelcomeFooter from './WelcomeFooter.vue'

// `scrolls`: the card may shrink to the screen, as a box inside it scrolls (the agreement).
// Otherwise a card that can't fit pushes the page down rather than spill over the foot.
// On a phone the scrolling card fills the column instead, and stops shrinking at its
// content's minimum (the box gives its own floor, AgreementScreen): with a phone's larger
// text there is no room for that floor, and a card free to shrink to nothing spilled its
// buttons over the foot (360x640, 130% text). The page scrolls then, as it does elsewhere.
// `hidesAboutLink`: the public About itself, whose foot has no link to it.
// `needsRoom`: the card holds one more way (Sign in with "Chat on WhatsApp"), which scrolled
// that screen by up to 153px (bug 162). So a phone's header leaves out its demo, a short
// phone's header its headline too (the card names the step, as on a short desktop), and a
// short desktop's card is a little tighter.
defineProps<{
  kicker?: string
  head?: string
  compact?: boolean
  scrolls?: boolean
  hidesAboutLink?: boolean
  needsRoom?: boolean
}>()
// Only for someone signed out: once in, the step itself or Account says where to ask.
const supportEmail = computed(() => (session.me?.signed_in === false ? session.me.support_email : null))
</script>

<template>
  <div class="flex h-dvh flex-col overflow-x-clip md:px-12 md:py-10 mid:md:py-6 short:md:py-4">
    <div
      class="mx-auto flex min-h-0 w-full max-w-[1320px] flex-1 flex-col md:grid md:grid-cols-[repeat(auto-fit,minmax(460px,1fr))] md:grid-rows-[minmax(0,1fr)] md:gap-12"
    >
      <header
        class="flex shrink-0 flex-col gap-3.5 rounded-b-[32px] bg-pattern-brand px-5 pt-[18px] pb-5 text-on-brand short:gap-2 short:pt-3 short:pb-4 md:hidden"
      >
        <div class="flex items-center justify-between gap-2"><AvaWordmark size="lg" /><LangSwitch on-brand /></div>
        <slot name="steps" />
        <div v-if="compact" class="flex flex-col gap-1">
          <span class="kicker text-gold!">{{ kicker }}</span>
          <h1 class="relative m-0 w-fit text-[28px] leading-[1.15] short:text-[24px]">
            {{ head }}<slot name="head-after" />
          </h1>
        </div>
        <template v-else>
          <i18n-t
            keypath="signin.headline"
            tag="h1"
            class="m-0 text-[27px] leading-[1.14] short:text-[22px]"
            :class="{ 'short:sr-only': needsRoom }"
            data-test="phone-headline"
            scope="global"
          >
            <template #chat
              ><span class="text-gold">{{ $t('signin.headlineChat') }}</span></template
            >
          </i18n-t>
          <div v-if="!needsRoom" class="h-[150px] mid:h-[96px] short:hidden" data-test="phone-demo">
            <DemoChat />
          </div>
        </template>
      </header>
      <section
        class="flex min-h-0 min-w-0 flex-1 flex-col gap-7 px-6 pt-5 pb-3 mid:gap-5 short:gap-4 short:pt-4 md:px-0 md:pt-0 md:pb-0 mid:md:gap-4 short:md:pt-0"
        :class="{ 'mid:max-md:gap-3 short:max-md:gap-2': supportEmail }"
        data-test="welcome-column"
      >
        <div class="flex items-center justify-between gap-2 max-md:hidden">
          <AvaWordmark size="lg" class="text-brand-ink" /><LangSwitch roomy />
        </div>
        <i18n-t
          keypath="signin.headline"
          tag="h1"
          class="m-0 mt-2 text-[58px] leading-[1.06] mid:mt-0 mid:text-[40px] short:text-[36px] max-md:hidden"
          :class="{ 'mid:sr-only': compact, 'short:sr-only': Boolean(head) }"
          data-test="welcome-headline"
          scope="global"
        >
          <template #chat
            ><span class="text-plum">{{ $t('signin.headlineChat') }}</span></template
          >
        </i18n-t>
        <div class="flex flex-wrap gap-2.5 text-sm font-semibold mid:hidden max-md:hidden" data-test="welcome-chips">
          <span class="flex items-center gap-2 rounded-[14px] bg-sunk px-3.5 py-2"
            ><Lock class="size-4" aria-hidden="true" />{{ $t('signin.onlyYou') }}</span
          >
          <span class="flex items-center gap-2 rounded-[14px] bg-sunk px-3.5 py-2"
            ><Ticket class="size-4" aria-hidden="true" />{{
              $t(session.me?.offer ? 'signin.firstMonthFree' : 'signin.startFree')
            }}</span
          >
          <RouterLink to="/terms" class="rounded-[14px] border border-line px-3.5 py-2 text-ink no-underline">{{
            $t('agreement.termsLink')
          }}</RouterLink>
        </div>
        <div v-if="$slots.steps" class="max-md:hidden" data-test="welcome-steps"><slot name="steps" /></div>
        <div
          class="flex max-w-[560px] flex-col gap-3.5 md:card md:gap-5 md:p-8 mid:md:gap-3.5 mid:md:p-6"
          :class="[needsRoom ? 'short:md:p-4' : 'short:md:p-5', { 'max-md:flex-1 md:min-h-0': scrolls }]"
          data-test="welcome-card"
        >
          <div v-if="(kicker || head) && !compact" class="flex flex-col gap-0.5 md:gap-1">
            <span v-if="kicker" class="kicker">{{ kicker }}</span>
            <h2
              class="m-0 text-[26px] leading-[1.15] short:text-[22px] md:text-[34px] md:leading-[1.1] short:md:text-[28px]"
            >
              {{ head }}
            </h2>
          </div>
          <div v-if="compact" class="flex flex-col gap-1 max-md:hidden">
            <span class="kicker">{{ kicker }}</span>
            <h2 class="relative m-0 w-fit text-[34px] leading-[1.1] short:text-[28px]">
              {{ head }}<slot name="head-after" />
            </h2>
          </div>
          <slot />
        </div>
        <WelcomeFooter :hides-about-link="hidesAboutLink" :support-email="supportEmail" />
      </section>
      <section
        class="flex min-w-0 flex-col gap-6 rounded-[32px] bg-pattern-brand px-10 py-9 short:py-6 text-on-brand shadow-[inset_-16px_0_0_rgb(0_0_0/0.12)] stacked:hidden"
        aria-hidden="true"
      >
        <div class="flex items-center gap-3 border-b border-on-brand/16 pb-5">
          <span class="grid size-12 place-items-center rounded-full bg-on-brand/12"><AvaKite class="w-9" /></span>
          <span class="flex flex-col"
            ><span class="text-[17px] font-bold">Yosan</span
            ><span class="text-[13px] text-on-brand-muted">{{ handle(session.me?.bot_username) }}</span></span
          >
        </div>
        <div class="min-h-0 flex-1"><DemoChat /></div>
      </section>
    </div>
  </div>
</template>
