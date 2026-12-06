<script setup lang="ts">
// The period at a glance on the brand card: what's left, written in with a pen nib, then
// spent and earned. On a phone the design puts both on one line, income in compact form.
// The big figure scales with the card's width (13cqi, at most the design's size): a figure
// takes about 0.5em a character, so up to 15 characters (Rp1.000.000.000) stay inside.
import { formatCompact, formatMoney } from '@/lib/money'

defineProps<{ label: string; shortLabel: string; spent: number; earned: number; currency?: string }>()
</script>

<template>
  <section
    class="@container flex flex-col gap-3 rounded-xs bg-brand px-[22px] py-5 text-white md:gap-[18px] md:px-8 md:py-7"
  >
    <span class="text-[13px] tracking-[0.06em] text-on-brand-muted uppercase md:text-[15px]">
      <span class="md:hidden">{{ shortLabel }}</span
      ><span class="max-md:hidden">{{ label }}</span>
    </span>
    <span class="relative w-fit">
      <span
        class="block animate-ink text-[clamp(24px,13cqi,38px)] leading-none font-semibold whitespace-nowrap tracking-[-0.02em] md:text-[clamp(28px,13cqi,56px)]"
        data-test="net"
      >
        {{ formatMoney(earned - spent, currency) }}
      </span>
      <span class="pen-nib" />
    </span>
    <div class="flex gap-3 text-[15px] md:hidden">
      <span
        ><span class="text-on-brand-muted">{{ $t('common.out') }}</span> {{ formatMoney(spent, currency) }}</span
      >
      <span class="text-mint">+{{ formatCompact(earned, currency) }}</span>
    </div>
    <div class="flex gap-10 text-[17px] max-md:hidden">
      <span class="flex flex-col gap-0.5">
        <span class="text-sm text-on-brand-muted">{{ $t('common.spending') }}</span
        >{{ formatMoney(spent, currency) }}
      </span>
      <span class="flex flex-col gap-0.5">
        <span class="text-sm text-on-brand-muted">{{ $t('common.income') }}</span>
        <span class="text-mint">+{{ formatMoney(earned, currency) }}</span>
      </span>
    </div>
  </section>
</template>
