<script setup lang="ts">
// Home before the first entry (boards StateEmpty, DesktopEmpty): on a phone the greeting row
// ("Selamat datang"), then the empty month card, three first steps, an empty ring where the
// categories will be, and a pointer to the person's chat (the bot, or WhatsApp), whose
// entries show here too. On a desktop the card carries the logo, the shortcuts sit under it,
// and the twelve months show as empty shimmering bars.
import { MessageCircle, Send } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { handle, mainChat } from '@/lib/person'
import { monthsFrom } from '@/lib/chart'
import { periodLabel } from '@/lib/dateRange'
import { monthName } from '@/lib/dates'
import { firstSteps } from '@/lib/firstSteps'
import { formatMoney } from '@/lib/money'
import { addMonths, currentMonth } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import { session } from '@/lib/session'
import AvaKite from '@/components/brand/AvaKite.vue'
import GreetingRow from './GreetingRow.vue'
import HomeShortcuts from './HomeShortcuts.vue'

const MONTHS_SHOWN = 12
const SHIMMER_STEP_SECONDS = 0.2 // each empty bar shimmers a beat after the one before

const { t, locale } = useI18n()
const kicker = computed(() => t('home.leftMonth', { month: monthName(locale.value, currentMonth()) }))
const bot = computed(() => handle(session.me?.bot_username) ?? t('signin.botFallback'))
// Without a chat yet, the bot: it is the one an email account connects.
const isOnWhatsApp = computed(() => mainChat(session.me) === 'whatsapp')
const chatHint = computed(() =>
  isOnWhatsApp.value
    ? { icon: MessageCircle, title: t('home.whatsappTitle'), note: t('home.whatsappNote') }
    : { icon: Send, title: t('home.telegramTitle'), note: t('home.telegramNote', { bot: bot.value }) },
)
const zero = computed(() => formatMoney(0))
const months = computed(() =>
  monthsFrom(addMonths(currentMonth(), 1 - MONTHS_SHOWN), MONTHS_SHOWN).map((month) =>
    periodLabel(month, 'month', locale.value as Lang),
  ),
)
const steps = computed(() => firstSteps())
</script>

<template>
  <!-- grid-cols-1 holds a phone's single column to the screen; left to size itself, it grew to
       its widest content and pushed the steps' buttons past the right edge. -->
  <div class="grid grid-cols-1 items-start gap-5 md:gap-6 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] lg:gap-x-10">
    <GreetingRow class="md:hidden" :name="session.me?.display_name ?? null" :greeting="$t('home.welcome')" />
    <div class="flex flex-col gap-5 md:gap-6">
      <section
        class="flex items-center gap-6 rounded-3xl bg-pattern-brand p-[22px] text-on-brand md:rounded-[28px] md:px-8 md:py-7"
      >
        <div class="flex min-w-0 flex-1 flex-col gap-2.5 md:gap-3">
          <span class="kicker text-on-brand-muted!">{{ kicker }}</span>
          <span class="font-display text-[40px] leading-none opacity-55 md:text-[52px] md:leading-[1.05]">{{
            zero
          }}</span>
          <span class="text-[15px] leading-[1.45] text-on-brand-muted md:text-base">{{ $t('home.emptyNote') }}</span>
        </div>
        <AvaKite class="dc-bob w-[132px] shrink-0 max-md:hidden" />
      </section>
      <HomeShortcuts class="max-md:hidden" :is-business="false" is-first-run />
      <section class="flex flex-col md:card md:px-6 md:pt-5 md:pb-2">
        <h2 class="m-0 mb-1 text-xl md:text-[22px]">{{ $t('home.startHere') }}</h2>
        <!-- A row grows with its text: at a fixed height, larger text ran into the next row (bug 262). -->
        <ol class="m-0 list-none p-0">
          <li v-for="(step, index) in steps" :key="step.title" class="border-b border-line last:border-b-0">
            <RouterLink
              :to="step.to"
              class="grid min-h-[60px] grid-cols-[32px_minmax(0,1fr)_auto] items-center gap-3 py-1.5 text-ink no-underline md:min-h-16 md:grid-cols-[34px_minmax(0,1fr)_auto] md:gap-3.5"
            >
              <span
                class="grid size-[30px] place-items-center rounded-full text-sm font-bold md:size-8"
                :class="
                  index === 0
                    ? 'bg-brand text-on-brand md:border-[1.5px] md:border-ink md:bg-transparent md:text-ink'
                    : 'border-[1.5px] border-ink'
                "
                >{{ index + 1 }}</span
              >
              <span class="flex flex-col">
                <span class="text-[15px] font-semibold md:text-base">{{ step.title }}</span>
                <span class="text-[13px] text-muted italic md:text-sm">{{ step.example }}</span>
              </span>
              <!-- The first step's chip sits at the row's right edge and breathes (grows 3.5%):
                   it grows from that edge, so at its largest it never passes the row (bug 146). -->
              <span
                class="font-bold whitespace-nowrap"
                :class="
                  index === 0
                    ? 'rounded-xl bg-plum px-3 py-[7px] text-[13px] text-on-accent max-md:origin-right motion-safe:max-md:animate-[dc-breathe_3.2s_ease-in-out_infinite] md:bg-transparent md:p-0 md:text-[15px] md:text-plum-ink'
                    : 'text-sm text-plum-ink md:text-[15px]'
                "
                >{{ step.action }}</span
              >
            </RouterLink>
          </li>
        </ol>
      </section>
    </div>
    <div class="flex flex-col gap-4 md:gap-6">
      <section class="flex flex-col gap-2.5 md:card md:gap-4 md:px-6 md:py-[22px]">
        <h2 class="m-0 text-xl md:text-[22px]">{{ $t('home.whereMoney') }}</h2>
        <div class="flex items-center gap-4 md:gap-5">
          <span
            class="dc-spin size-24 shrink-0 rounded-full border-12 border-dashed border-line md:size-[140px] md:border-[14px]"
            aria-hidden="true"
          />
          <span class="text-sm leading-[1.45] text-muted md:text-[15px] md:leading-normal">{{
            $t('home.emptyCategories')
          }}</span>
        </div>
      </section>
      <section class="card flex flex-col gap-3.5 px-6 py-[22px] max-md:hidden">
        <h2 class="m-0 text-[22px]">{{ $t('home.last12') }}</h2>
        <div
          class="flex h-[70px] items-end gap-2 border-b border-line pb-[3px]"
          role="img"
          :aria-label="$t('home.noMonths')"
        >
          <span
            v-for="(month, index) in months"
            :key="month"
            class="dc-shimmer h-2 flex-1 rounded-[4px] bg-line"
            :style="{ animationDelay: `${index * SHIMMER_STEP_SECONDS}s` }"
          />
        </div>
        <div class="flex gap-2 text-xs text-muted" aria-hidden="true">
          <span v-for="month in months" :key="month" class="flex-1 text-center">{{ month }}</span>
        </div>
      </section>
      <aside
        data-test="chat-hint"
        class="flex items-start gap-3 rounded-[20px] border border-dashed border-(--other) bg-card px-4 py-3.5"
      >
        <span class="grid size-9 shrink-0 place-items-center rounded-full bg-(--cat-blue-tint) text-(--cat-blue-ink)">
          <component :is="chatHint.icon" class="size-[18px]" aria-hidden="true" />
        </span>
        <span class="flex flex-col gap-1">
          <span class="text-[15px] font-bold">{{ chatHint.title }}</span>
          <span class="text-[13px] leading-[1.45] text-muted">{{ chatHint.note }}</span>
        </span>
      </aside>
    </div>
  </div>
</template>
