<script setup lang="ts">
// Home before the first entry: an empty month card, three first steps, and a pointer to
// the Telegram bot, whose entries show here too.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { session } from '@/lib/session'
import SectionHead from '@/components/SectionHead.vue'

const { t } = useI18n()
const bot = computed(() => (session.me?.bot_username ? `@${session.me.bot_username}` : 'bot Ava'))
const steps = computed(() => [
  { title: t('home.steps.first'), to: '/add' },
  { title: t('home.steps.income'), to: '/add' },
  { title: t('home.steps.ask'), to: '/ask' },
])
</script>

<template>
  <div class="grid gap-8 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] lg:gap-11">
    <div class="flex flex-col gap-6">
      <section class="flex flex-col gap-3.5 rounded-xs bg-brand px-[22px] py-6 text-white md:px-[30px]">
        <span class="text-[13px] tracking-[0.06em] text-on-brand-muted uppercase md:text-[15px]">{{
          $t('home.welcome')
        }}</span>
        <span class="text-[38px] leading-none font-semibold opacity-55 md:text-[56px]">Rp0</span>
        <span class="text-[17px] text-on-brand-muted">{{ $t('home.emptyNote') }}</span>
      </section>
      <section class="flex flex-col gap-1.5">
        <SectionHead :title="$t('home.startHere')" />
        <ol class="m-0 list-none p-0">
          <li v-for="(step, index) in steps" :key="step.title" class="border-b border-line">
            <RouterLink
              :to="step.to"
              class="grid grid-cols-[30px_minmax(0,1fr)] items-center gap-3 py-2.5 text-ink no-underline"
            >
              <span class="grid size-7 place-items-center rounded-full border border-ink text-sm italic">{{
                index + 1
              }}</span>
              <span class="text-[17px]">{{ step.title }}</span>
            </RouterLink>
          </li>
        </ol>
      </section>
    </div>
    <div class="flex flex-col gap-4">
      <SectionHead :title="$t('home.whereMoney')" />
      <div class="flex items-center gap-5">
        <span class="size-[140px] shrink-0 rounded-full border-[14px] border-dashed border-line" aria-hidden="true" />
        <span class="text-base leading-normal text-muted">{{ $t('home.emptyCategories') }}</span>
      </div>
      <aside class="flex flex-col gap-2 rounded-xs border border-dashed border-line p-[18px]">
        <span class="font-semibold">{{ $t('home.telegramTitle') }}</span>
        <span class="text-[15px] text-muted">{{ $t('home.telegramNote', { bot }) }}</span>
      </aside>
    </div>
  </div>
</template>
