<script setup lang="ts">
// Everything before Ava's pages (signing in, loading, waiting for approval): Ava's brand
// panel with a short demo, beside a ruled page that holds the step at hand. Both feet
// link to the agreement (D35), which anyone may read before signing in. On a wide desktop
// the two halves share the screen, and the headline, demo and step grow to fill it.
import { Lock } from 'lucide-vue-next'
import AvaWordmark from '@/components/AvaWordmark.vue'
import LangSwitch from '@/layout/LangSwitch.vue'
import DemoChat from './DemoChat.vue'

defineProps<{ kicker?: string; head?: string }>()
</script>

<template>
  <div class="grid min-h-dvh md:grid-cols-[minmax(360px,540px)_minmax(0,1fr)] xl:grid-cols-2">
    <!-- The brand panel is the notebook's cover, with a spine shadow along its inner edge. -->
    <section
      class="flex flex-col gap-3.5 bg-pattern-brand px-6 pt-10 pb-6 text-on-brand shadow-[inset_0_-10px_0_rgb(0_0_0/0.16)] md:gap-7 md:px-14 md:pt-12 md:pb-11 xl:gap-9 xl:px-20 xl:pt-16 md:shadow-[inset_-16px_0_0_rgb(0_0_0/0.16),inset_-17px_0_0_rgb(255_255_255/0.08)]"
    >
      <div class="flex items-center justify-between"><AvaWordmark size="hero" /><LangSwitch class="md:hidden" /></div>
      <h1
        class="m-0 text-[32px] leading-[1.08] font-semibold tracking-[-0.02em] text-balance md:text-[50px] xl:text-[64px]"
      >
        {{ $t('signin.headline') }}
      </h1>
      <div class="max-w-[400px] max-md:h-[140px] md:min-h-0 md:flex-1 xl:max-w-[540px]"><DemoChat /></div>
      <div class="flex gap-6 text-[15px] text-on-brand-muted max-md:hidden">
        <span class="flex items-center gap-2"
          ><Lock class="size-4" aria-hidden="true" />{{ $t('signin.onlyYou') }}</span
        >
        <span>{{ $t('signin.inviteOnly') }}</span>
        <RouterLink to="/terms" class="text-inherit underline-offset-4 hover:text-on-brand hover:underline">{{
          $t('agreement.termsLink')
        }}</RouterLink>
      </div>
    </section>
    <section
      class="relative flex flex-col bg-page bg-[repeating-linear-gradient(to_bottom,transparent_0,transparent_35px,var(--line)_35px,var(--line)_36px)] pt-[18px] pr-6 pb-[26px] pl-10 md:flex-row md:items-center md:px-24 md:py-8 xl:px-32"
    >
      <span class="absolute inset-y-0 left-6 w-px bg-blush md:left-20" aria-hidden="true" />
      <LangSwitch class="absolute top-6 right-6 max-md:hidden" />
      <div class="flex w-full max-w-[420px] flex-1 flex-col gap-7 max-md:gap-5 xl:max-w-[520px] xl:gap-9">
        <div v-if="kicker || head" class="flex flex-col gap-2">
          <span v-if="kicker" class="kicker max-md:hidden">{{ kicker }}</span>
          <h2 class="m-0 text-[28px] leading-[1.08] font-semibold tracking-[-0.015em] md:text-[42px]">
            <span v-if="kicker" class="md:hidden">{{ kicker }}</span
            ><span :class="kicker ? 'max-md:hidden' : ''">{{ head }}</span>
          </h2>
        </div>
        <slot />
        <span class="mt-auto flex flex-wrap items-center gap-2 pt-4 text-[13px] text-muted md:hidden">
          <Lock class="size-3.5" aria-hidden="true" />{{ $t('signin.onlyYouLong') }}
          <RouterLink to="/terms" class="text-plum-ink hover:underline">{{ $t('agreement.termsLink') }}</RouterLink>
        </span>
      </div>
    </section>
  </div>
</template>
