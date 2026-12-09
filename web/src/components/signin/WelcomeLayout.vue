<script setup lang="ts">
// Everything before Yosan's pages: signing in, loading, waiting for approval, the agreement
// and the first setup (boards SignIn, DesktopSignIn, Agreement, Setup). On a phone a brand
// header opens the page: the wordmark and the language, then the headline over a short demo,
// or with `compact` the step's kicker and title (Agreement, Setup). On a desktop the page
// sits on the pattern: the headline, three chips and the step on a card on the left, the bot
// chatting in a brand panel on the right. The `steps` slot holds Setup's step indicator;
// `head-after` sits at the end of a compact title (SetupSuccess's burst).
// Both feet link to the agreement (D35), which anyone may read before signing in.
import { Lock, Ticket } from 'lucide-vue-next'
import AvaKite from '@/components/AvaKite.vue'
import AvaWordmark from '@/components/AvaWordmark.vue'
import LangSwitch from '@/layout/LangSwitch.vue'
import { handle } from '@/lib/person'
import { session } from '@/lib/session'
import DemoChat from './DemoChat.vue'

defineProps<{ kicker?: string; head?: string; compact?: boolean }>()
</script>

<template>
  <div class="min-h-dvh md:px-12 md:py-10">
    <div
      class="mx-auto grid max-w-[1320px] md:grid-cols-[repeat(auto-fit,minmax(460px,1fr))] md:items-stretch md:gap-12"
    >
      <header
        class="flex flex-col gap-3.5 rounded-b-[32px] bg-pattern-brand px-5 pt-[18px] pb-5 text-on-brand md:hidden"
      >
        <div class="flex items-center justify-between gap-2"><AvaWordmark size="lg" /><LangSwitch on-brand /></div>
        <slot name="steps" />
        <div v-if="compact" class="flex flex-col gap-1">
          <span class="kicker text-gold!">{{ kicker }}</span>
          <h1 class="relative m-0 w-fit text-[28px] leading-[1.15]">{{ head }}<slot name="head-after" /></h1>
        </div>
        <template v-else>
          <i18n-t keypath="signin.headline" tag="h1" class="m-0 text-[27px] leading-[1.14]" scope="global">
            <template #chat
              ><span class="text-gold">{{ $t('signin.headlineChat') }}</span></template
            >
          </i18n-t>
          <div class="h-[150px]"><DemoChat /></div>
        </template>
      </header>
      <section class="flex min-w-0 flex-col gap-7 px-6 pt-5 pb-5 md:px-0 md:pt-0">
        <div class="flex items-center justify-between gap-2 max-md:hidden">
          <AvaWordmark size="lg" class="text-brand-ink" /><LangSwitch roomy />
        </div>
        <i18n-t
          keypath="signin.headline"
          tag="h1"
          class="m-0 mt-2 text-[58px] leading-[1.06] max-md:hidden"
          scope="global"
        >
          <template #chat
            ><span class="text-plum">{{ $t('signin.headlineChat') }}</span></template
          >
        </i18n-t>
        <div class="flex flex-wrap gap-2.5 text-sm font-semibold max-md:hidden">
          <span class="flex items-center gap-2 rounded-[14px] bg-sunk px-3.5 py-2"
            ><Lock class="size-4" aria-hidden="true" />{{ $t('signin.onlyYou') }}</span
          >
          <span class="flex items-center gap-2 rounded-[14px] bg-sunk px-3.5 py-2"
            ><Ticket class="size-4" aria-hidden="true" />{{ $t('signin.inviteOnly') }}</span
          >
          <RouterLink to="/terms" class="rounded-[14px] border border-line px-3.5 py-2 text-ink no-underline">{{
            $t('agreement.termsLink')
          }}</RouterLink>
        </div>
        <div class="max-md:hidden"><slot name="steps" /></div>
        <div class="flex max-w-[560px] flex-col gap-3.5 md:card md:gap-5 md:p-8">
          <div v-if="(kicker || head) && !compact" class="flex flex-col gap-0.5 md:gap-1">
            <span v-if="kicker" class="kicker">{{ kicker }}</span>
            <h2 class="m-0 text-[26px] leading-[1.15] md:text-[34px] md:leading-[1.1]">{{ head }}</h2>
          </div>
          <div v-if="compact" class="flex flex-col gap-1 max-md:hidden">
            <span class="kicker">{{ kicker }}</span>
            <h2 class="relative m-0 w-fit text-[34px] leading-[1.1]">{{ head }}<slot name="head-after" /></h2>
          </div>
          <slot />
        </div>
        <span class="mt-auto flex flex-wrap items-center gap-1.5 pt-4 text-[13px] text-muted md:hidden">
          <Lock class="size-3.5" aria-hidden="true" />{{ $t('signin.onlyYouLong') }}
          <span aria-hidden="true">·</span>
          <RouterLink to="/terms" class="font-semibold">{{ $t('agreement.termsLink') }}</RouterLink>
        </span>
      </section>
      <section
        class="flex min-h-[780px] min-w-0 flex-col gap-6 rounded-[32px] bg-pattern-brand px-10 py-9 text-on-brand shadow-[inset_-16px_0_0_rgb(0_0_0/0.12)] max-md:hidden"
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
