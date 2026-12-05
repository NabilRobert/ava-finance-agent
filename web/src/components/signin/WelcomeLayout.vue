<script setup lang="ts">
// Everything before Ava's pages (signing in, loading, waiting for approval): Ava's brand
// panel with a short demo, beside a ruled page that holds the step at hand.
import { Lock } from 'lucide-vue-next'
import AvaWordmark from '@/components/AvaWordmark.vue'
import LangSwitch from '@/layout/LangSwitch.vue'
import DemoChat from './DemoChat.vue'

defineProps<{ kicker?: string; head?: string }>()
</script>

<template>
  <div class="grid min-h-dvh md:grid-cols-[minmax(360px,540px)_minmax(0,1fr)]">
    <section class="flex flex-col gap-5 bg-brand px-6 pt-10 pb-6 text-white md:gap-7 md:px-14 md:pt-12 md:pb-11">
      <div class="flex items-center justify-between"><AvaWordmark size="hero" /><LangSwitch class="md:hidden" /></div>
      <h1 class="m-0 text-[32px] leading-[1.08] font-semibold tracking-[-0.02em] text-balance md:text-[50px]">
        {{ $t('signin.headline') }}
      </h1>
      <div class="flex max-w-[400px] flex-1 flex-col justify-end max-md:h-[150px] max-md:overflow-hidden">
        <DemoChat />
      </div>
      <div class="flex gap-6 text-[15px] text-on-brand-muted max-md:hidden">
        <span class="flex items-center gap-2"
          ><Lock class="size-4" aria-hidden="true" />{{ $t('signin.onlyYou') }}</span
        >
        <span>{{ $t('signin.inviteOnly') }}</span>
      </div>
    </section>
    <section
      class="relative flex items-center bg-page bg-[repeating-linear-gradient(to_bottom,transparent_0,transparent_35px,var(--line)_35px,var(--line)_36px)] px-10 py-8 md:px-24"
    >
      <span class="absolute inset-y-0 left-6 w-px bg-blush md:left-20" aria-hidden="true" />
      <LangSwitch class="absolute top-6 right-6 max-md:hidden" />
      <div class="flex w-full max-w-[420px] flex-col gap-7">
        <div v-if="kicker || head" class="flex flex-col gap-2">
          <span v-if="kicker" class="kicker">{{ kicker }}</span>
          <h2 v-if="head" class="m-0 text-[28px] leading-[1.08] font-semibold tracking-[-0.015em] md:text-[42px]">
            {{ head }}
          </h2>
        </div>
        <slot />
      </div>
    </section>
  </div>
</template>
